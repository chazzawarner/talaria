//! Read-only 3D replay of a talaria run. It draws recorded telemetry and computes no dynamics,
//! so nothing seen here is evidence beyond what run.json already contains.

mod run;

use std::{path::PathBuf, process::ExitCode, time::Duration};

use bevy::{
    app::ScheduleRunnerPlugin,
    camera::{ImageRenderTarget, RenderTarget},
    input::mouse::{AccumulatedMouseMotion, AccumulatedMouseScroll, MouseScrollUnit},
    prelude::*,
    render::render_resource::TextureFormat,
    render::view::window::screenshot::{Screenshot, ScreenshotCaptured, save_to_disk},
    window::ExitCondition,
    winit::WinitPlugin,
};
use run::{Enu, Run, Sample, norm};

const USAGE: &str =
    "usage: talaria-viewer RUN.json [--at SECONDS] [--overview] [--screenshot OUT.png]
  --at          start paused at this time
  --overview    frame the whole flight instead of following the lander
  --screenshot  save one frame and exit";

const PLAN: Color = Color::srgb(0.75, 0.78, 0.85);
const TRUTH: Color = Color::srgb(0.25, 0.75, 1.0);
const LIMIT: Color = Color::srgb(1.0, 0.75, 0.25);
/// Frames to wait before a screenshot, so pipelines and fonts are ready.
const WARM_UP_FRAMES: u32 = 60;

/// ENU metres (z up) to Bevy world units (metres, y up, right-handed).
fn world(p: Enu) -> Vec3 {
    Vec3::new(p[0] as f32, p[2] as f32, -p[1] as f32)
}

#[derive(Resource)]
struct Replay {
    run: Run,
    time: f64,
    speed: f64,
    playing: bool,
    plan: Vec<Vec3>,
    flown: Vec<Vec3>,
}

/// Camera distance when following the lander, metres.
const FOLLOW_DISTANCE: f32 = 45.0;

impl Replay {
    /// Camera distance that frames the whole flight.
    fn overview_distance(&self) -> f32 {
        let target = world(self.run.scenario.target.position_m);
        self.flown
            .iter()
            .map(|p| p.distance(target))
            .fold(100.0, f32::max)
            * 1.5
    }

    fn now(&self) -> Sample {
        self.run.sample(self.time)
    }
}

#[derive(Resource)]
struct Capture {
    path: PathBuf,
    frames: u32,
    /// Shared by the camera and the screenshot. They are matched on the whole value, scale
    /// factor included; a mismatch silently captures black.
    target: RenderTarget,
}

#[derive(Resource)]
struct Orbit {
    yaw: f32,
    pitch: f32,
    distance: f32,
    follow: bool,
}

#[derive(Component)]
struct Lander;
#[derive(Component)]
struct Plume;
#[derive(Component)]
struct Hud;
#[derive(Component)]
struct Scrubber;

struct Args {
    file: PathBuf,
    at: Option<f64>,
    overview: bool,
    screenshot: Option<PathBuf>,
}

fn parse_args() -> Result<Args, String> {
    let (mut file, mut at, mut overview, mut screenshot) = (None, None, false, None);
    let mut args = std::env::args().skip(1);
    while let Some(arg) = args.next() {
        let mut value = || args.next().ok_or(format!("{arg} needs a value"));
        match arg.as_str() {
            "--at" => at = Some(value()?.parse().map_err(|_| "--at needs a number")?),
            "--overview" => overview = true,
            "--screenshot" => screenshot = Some(value()?.into()),
            flag if flag.starts_with('-') => return Err(format!("unknown option {flag}")),
            _ if file.is_none() => file = Some(arg.into()),
            _ => return Err("only one run can be opened".into()),
        }
    }
    Ok(Args {
        file: file.ok_or("no run given")?,
        at,
        overview,
        screenshot,
    })
}

fn main() -> ExitCode {
    let args = match parse_args() {
        Ok(args) => args,
        Err(error) => {
            eprintln!("error: {error}\n{USAGE}");
            return ExitCode::from(2);
        }
    };
    let loaded = std::fs::read_to_string(&args.file)
        .map_err(|e| e.to_string())
        .and_then(|text| Run::parse(&text));
    let run = match loaded {
        Ok(run) => run,
        Err(error) => {
            eprintln!("error: {}: {error}", args.file.display());
            return ExitCode::FAILURE;
        }
    };
    let flown = run
        .telemetry
        .position_m
        .iter()
        .copied()
        .map(world)
        .collect();
    let plan = run
        .guidance
        .reference
        .iter()
        .flat_map(|r| r.position_m.iter().copied().map(world))
        .collect();
    let title = format!("{} | {}", run.scenario.name, run.guidance.algorithm);

    let replay = Replay {
        time: args.at.unwrap_or(0.0).clamp(0.0, run.duration()),
        playing: args.at.is_none() && args.screenshot.is_none(),
        speed: 1.0,
        plan,
        flown,
        run,
    };
    let distance = if args.overview {
        replay.overview_distance()
    } else {
        FOLLOW_DISTANCE
    };

    let mut app = App::new();
    let window = Window {
        title,
        resolution: (1280, 800).into(),
        ..default()
    };
    if args.screenshot.is_none() {
        app.add_plugins(DefaultPlugins.set(WindowPlugin {
            primary_window: Some(window),
            ..default()
        }));
    } else {
        // Headless: no window and no windowing backend, so nothing appears on the desktop.
        app.add_plugins(
            DefaultPlugins
                .set(WindowPlugin {
                    primary_window: None,
                    exit_condition: ExitCondition::DontExit,
                    ..default()
                })
                .disable::<WinitPlugin>(),
        )
        .add_plugins(ScheduleRunnerPlugin::run_loop(Duration::from_millis(16)));
    }
    app.insert_resource(ClearColor(Color::srgb(0.10, 0.075, 0.07)))
        .insert_resource(GlobalAmbientLight {
            brightness: 250.0,
            ..default()
        })
        .insert_resource(Orbit {
            yaw: 0.7,
            pitch: 0.12,
            distance,
            follow: !args.overview,
        })
        .insert_resource(replay)
        .add_systems(Startup, setup)
        .add_systems(Update, (playback, orbit, (pose, draw_lines, hud)).chain());
    if let Some(path) = args.screenshot {
        let image = Image::new_target_texture(2560, 1600, TextureFormat::Rgba8UnormSrgb, None);
        let image = app.world_mut().resource_mut::<Assets<Image>>().add(image);
        app.insert_resource(Capture {
            path,
            frames: 0,
            target: RenderTarget::Image(ImageRenderTarget {
                handle: image,
                scale_factor: 2.0,
            }),
        })
        .add_systems(Last, capture);
    }
    match app.run() {
        AppExit::Success => ExitCode::SUCCESS,
        AppExit::Error(code) => ExitCode::from(code.get()),
    }
}

fn setup(
    mut commands: Commands,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    mut gizmos: ResMut<GizmoConfigStore>,
    replay: Res<Replay>,
    capture: Option<Res<Capture>>,
) {
    gizmos.config_mut::<DefaultGizmoConfigGroup>().0.line.width = 2.5;
    let mut paint = |r, g, b, metallic| {
        materials.add(StandardMaterial {
            base_color: Color::srgb(r, g, b),
            metallic,
            perceptual_roughness: 0.6,
            ..default()
        })
    };
    let (ground, foil, dark) = (
        paint(0.42, 0.20, 0.12, 0.0),
        paint(0.85, 0.68, 0.32, 0.7),
        paint(0.2, 0.2, 0.22, 0.6),
    );
    let plume = materials.add(StandardMaterial {
        base_color: Color::srgba(1.0, 0.62, 0.25, 0.65),
        emissive: LinearRgba::rgb(8.0, 3.0, 0.8),
        alpha_mode: AlphaMode::Add,
        unlit: true,
        ..default()
    });

    let target = world(replay.run.scenario.target.position_m);
    commands.spawn((
        Mesh3d(meshes.add(Plane3d::default().mesh().size(40_000.0, 40_000.0))),
        MeshMaterial3d(ground),
        Transform::from_xyz(target.x, -0.05, target.z),
    ));
    commands.spawn((
        DirectionalLight {
            illuminance: 9_000.0,
            shadow_maps_enabled: true,
            ..default()
        },
        Transform::from_xyz(3.0, 4.0, 2.0).looking_at(Vec3::ZERO, Vec3::Y),
    ));
    let mut camera = commands.spawn((
        Camera3d::default(),
        // Without a window there is no default camera for the UI to attach to.
        IsDefaultUiCamera,
        Projection::Perspective(PerspectiveProjection {
            far: 60_000.0,
            ..default()
        }),
    ));
    if let Some(capture) = capture {
        camera.insert(capture.target.clone());
    }

    // Origin of the lander entity is the tracked point: the bottom of the drawn legs.
    let (radius, height) = (
        replay.run.vehicle.visual.body_radius_m as f32,
        replay.run.vehicle.visual.body_height_m as f32,
    );
    let leg = radius * 1.1;
    let floor = leg * 0.75;
    commands
        .spawn((Lander, Transform::default(), Visibility::default()))
        .with_children(|p| {
            p.spawn((
                Mesh3d(meshes.add(Cylinder::new(radius, height * 0.6).mesh().resolution(8))),
                MeshMaterial3d(foil.clone()),
                Transform::from_xyz(0.0, floor + height * 0.3, 0.0),
            ));
            p.spawn((
                Mesh3d(meshes.add(ConicalFrustum {
                    radius_top: radius * 0.45,
                    radius_bottom: radius * 0.8,
                    height: height * 0.4,
                })),
                MeshMaterial3d(dark.clone()),
                Transform::from_xyz(0.0, floor + height * 0.8, 0.0),
            ));
            let (strut, pad) = (
                meshes.add(Cylinder::new(radius * 0.05, leg)),
                meshes.add(Cylinder::new(radius * 0.2, 0.1)),
            );
            for i in 0..4 {
                let around = Quat::from_rotation_y((i as f32 + 0.5) * std::f32::consts::FRAC_PI_2);
                let out = around * Vec3::X;
                let (top, foot) = (
                    out * radius * 0.9 + Vec3::Y * floor * 1.2,
                    out * radius * 1.5,
                );
                p.spawn((
                    Mesh3d(strut.clone()),
                    MeshMaterial3d(dark.clone()),
                    Transform::from_translation((top + foot) / 2.0)
                        .with_rotation(Quat::from_rotation_arc(Vec3::Y, (top - foot).normalize()))
                        .with_scale(Vec3::new(1.0, (top - foot).length() / leg, 1.0)),
                ));
                p.spawn((
                    Mesh3d(pad.clone()),
                    MeshMaterial3d(dark.clone()),
                    Transform::from_translation(foot + Vec3::Y * 0.05),
                ));
            }
            // Unit-length cone with its base at the nozzle, pointing down; scaled by thrust.
            p.spawn((
                Transform::from_xyz(0.0, floor, 0.0),
                Plume,
                Visibility::default(),
            ))
            .with_children(|p| {
                p.spawn((
                    Mesh3d(meshes.add(Cone {
                        radius: radius * 0.35,
                        height: 1.0,
                    })),
                    MeshMaterial3d(plume),
                    Transform::from_xyz(0.0, -0.5, 0.0)
                        .with_rotation(Quat::from_rotation_x(std::f32::consts::PI)),
                ));
            });
        });

    let panel = |top, bottom| Node {
        position_type: PositionType::Absolute,
        left: px(16),
        top,
        bottom,
        padding: UiRect::all(px(12)),
        ..default()
    };
    let shade = BackgroundColor(Color::srgba(0.0, 0.0, 0.0, 0.55));
    let font = TextFont {
        font_size: FontSize::Px(15.0),
        ..default()
    };
    commands.spawn((
        Hud,
        Text::default(),
        font.clone(),
        panel(px(16), auto()),
        shade,
    ));
    commands.spawn((
        Text::new(
            "space play/pause   left/right step   up/down speed   R restart   F follow/overview\n\
             drag to orbit   scroll to zoom",
        ),
        font.with_font_size(13.0),
        panel(auto(), px(28)),
        shade,
    ));
    commands.spawn((
        Scrubber,
        Node {
            position_type: PositionType::Absolute,
            left: px(0),
            bottom: px(0),
            height: px(6),
            ..default()
        },
        BackgroundColor(TRUTH),
    ));
}

fn playback(keys: Res<ButtonInput<KeyCode>>, time: Res<Time>, mut replay: ResMut<Replay>) {
    let end = replay.run.duration();
    if keys.just_pressed(KeyCode::Space) {
        if replay.time >= end {
            replay.time = 0.0;
        }
        replay.playing = !replay.playing;
    }
    if keys.just_pressed(KeyCode::KeyR) {
        replay.time = 0.0;
    }
    if keys.just_pressed(KeyCode::ArrowUp) {
        replay.speed = (replay.speed * 2.0).min(16.0);
    }
    if keys.just_pressed(KeyCode::ArrowDown) {
        replay.speed = (replay.speed / 2.0).max(0.125);
    }
    let step =
        f64::from(keys.pressed(KeyCode::ArrowRight)) - f64::from(keys.pressed(KeyCode::ArrowLeft));
    let rate = if step != 0.0 {
        replay.playing = false;
        step * 5.0
    } else if replay.playing {
        replay.speed
    } else {
        0.0
    };
    replay.time = (replay.time + rate * time.delta_secs_f64()).clamp(0.0, end);
    if replay.time >= end {
        replay.playing = false;
    }
}

fn orbit(
    buttons: Res<ButtonInput<MouseButton>>,
    keys: Res<ButtonInput<KeyCode>>,
    motion: Res<AccumulatedMouseMotion>,
    scroll: Res<AccumulatedMouseScroll>,
    replay: Res<Replay>,
    mut orbit: ResMut<Orbit>,
    mut camera: Single<&mut Transform, With<Camera3d>>,
) {
    let target = world(replay.run.scenario.target.position_m);
    if keys.just_pressed(KeyCode::KeyF) {
        orbit.follow = !orbit.follow;
        orbit.distance = if orbit.follow {
            FOLLOW_DISTANCE
        } else {
            replay.overview_distance()
        };
    }
    if buttons.pressed(MouseButton::Left) {
        orbit.yaw -= motion.delta.x * 0.005;
        orbit.pitch = (orbit.pitch + motion.delta.y * 0.005).clamp(-1.5, 1.5);
    }
    let notches = match scroll.unit {
        MouseScrollUnit::Line => scroll.delta.y * 0.1,
        MouseScrollUnit::Pixel => scroll.delta.y * 0.002,
    };
    orbit.distance = (orbit.distance * (-notches).exp()).clamp(8.0, 20_000.0);
    let focus = if orbit.follow {
        world(replay.now().position) + Vec3::Y * 2.0
    } else {
        target + (replay.flown[0] - target) * 0.45
    };
    let direction = Quat::from_euler(EulerRot::YXZ, orbit.yaw, -orbit.pitch, 0.0) * Vec3::Z;
    let mut eye = focus + direction * orbit.distance;
    eye.y = eye.y.max(1.0);
    **camera = Transform::from_translation(eye).looking_at(focus, Vec3::Y);
}

fn pose(
    replay: Res<Replay>,
    mut lander: Single<&mut Transform, (With<Lander>, Without<Plume>)>,
    mut plume: Single<(&mut Transform, &mut Visibility), With<Plume>>,
) {
    let now = replay.now();
    lander.translation = world(now.position);
    let thrust = norm(now.force);
    let (transform, visibility) = &mut *plume;
    if thrust > 0.0 {
        // A point mass has no attitude; the engine axis is drawn along the applied force.
        lander.rotation = Quat::from_rotation_arc(Vec3::Y, world(now.force).normalize());
        transform.scale.y = 1.0 + 9.0 * (thrust / replay.run.vehicle.engine.max_thrust_n) as f32;
        **visibility = Visibility::Inherited;
    } else {
        // Final state: keep the last attitude it was drawn with, engine off.
        let last = replay
            .run
            .telemetry
            .applied_force_n
            .iter()
            .rev()
            .find(|f| norm(**f) > 0.0);
        if let Some(force) = last {
            lander.rotation = Quat::from_rotation_arc(Vec3::Y, world(*force).normalize());
        }
        **visibility = Visibility::Hidden;
    }
}

fn draw_lines(
    mut gizmos: Gizmos,
    replay: Res<Replay>,
    orbit: Res<Orbit>,
    camera: Single<&Transform, With<Camera3d>>,
) {
    let target = world(replay.run.scenario.target.position_m);
    gizmos.linestrip(replay.plan.iter().copied(), PLAN);
    let shown = replay
        .run
        .telemetry
        .time_s
        .partition_point(|&t| t <= replay.time);
    let here = world(replay.now().position);
    gizmos.linestrip(replay.flown[..shown].iter().copied().chain([here]), TRUTH);

    if !orbit.follow {
        // The lander is under a pixel from here, so ring it at constant screen size.
        let ring = Isometry3d::new(here, camera.rotation);
        gizmos.circle(ring, orbit.distance * 0.01, Color::WHITE);
    }

    let flat = Quat::from_rotation_x(std::f32::consts::FRAC_PI_2);
    for radius in [5.0, 25.0, 100.0, 500.0, 1000.0] {
        gizmos
            .circle(
                Isometry3d::new(target + Vec3::Y * 0.1, flat),
                radius,
                Color::srgb(0.7, 0.45, 0.35),
            )
            .resolution(96);
    }
    if let Some(angle) = replay.run.scenario.constraints.glide_slope_half_angle_deg {
        // Draw the cone only as high as the flight and no wider than 4 km.
        let top = replay
            .flown
            .iter()
            .map(|p| p.y - target.y)
            .fold(0.0, f32::max);
        let slope = (angle.to_radians().tan()) as f32;
        let height = top.min(4000.0 / slope);
        let color = LIMIT.with_alpha(0.35);
        for i in 0..24 {
            let around = Quat::from_rotation_y(i as f32 / 24.0 * std::f32::consts::TAU);
            gizmos.line(
                target,
                target + around * Vec3::new(height * slope, height, 0.0),
                color,
            );
        }
        for f in [0.25, 0.5, 0.75, 1.0] {
            let centre = target + Vec3::Y * height * f;
            gizmos
                .circle(Isometry3d::new(centre, flat), height * f * slope, color)
                .resolution(96);
        }
    }
}

fn hud(
    replay: Res<Replay>,
    mut text: Single<&mut Text, With<Hud>>,
    mut bar: Single<&mut Node, With<Scrubber>>,
) {
    let (run, now) = (&replay.run, replay.now());
    let target = run.scenario.target.position_m;
    let offset: Enu = std::array::from_fn(|i| now.position[i] - target[i]);
    text.0 = format!(
        "{}  |  {}  |  {}\noutcome        {} ({})\n\n\
         time           {:6.2} / {:.2} s   {}\nheight         {:8.1} m\nground range   {:8.1} m\n\
         vertical       {:8.2} m/s\nhorizontal     {:8.2} m/s\nthrust         {:8.2} kN  ({:.0}%)\n\
         propellant     {:8.1} kg\n\nblue: flown   grey: plan   amber: glide slope\n\
         attitude is drawn along thrust; this model has none",
        run.scenario.name,
        run.vehicle.id,
        run.guidance.algorithm,
        run.outcome,
        if run.passed {
            "all checks pass"
        } else {
            "CHECKS FAILED"
        },
        replay.time,
        run.duration(),
        if replay.playing {
            format!("x{}", replay.speed)
        } else {
            "paused".into()
        },
        offset[2],
        offset[0].hypot(offset[1]),
        now.velocity[2],
        now.velocity[0].hypot(now.velocity[1]),
        norm(now.force) / 1e3,
        100.0 * norm(now.force) / run.vehicle.engine.max_thrust_n,
        now.mass - run.vehicle.dry_mass_kg,
    );
    bar.width = percent((replay.time / run.duration() * 100.0) as f32);
}

fn capture(mut commands: Commands, mut capture: ResMut<Capture>) {
    capture.frames += 1;
    if capture.frames == WARM_UP_FRAMES {
        commands
            .spawn(Screenshot(capture.target.clone()))
            .observe(save_to_disk(capture.path.clone()))
            .observe(
                |_: On<ScreenshotCaptured>, mut exit: MessageWriter<AppExit>| {
                    exit.write(AppExit::Success);
                },
            );
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn enu_maps_to_a_right_handed_y_up_world() {
        let (e, n, u) = (
            world([1.0, 0.0, 0.0]),
            world([0.0, 1.0, 0.0]),
            world([0.0, 0.0, 1.0]),
        );
        assert_eq!(u, Vec3::Y);
        assert_eq!(e.cross(n), u);
    }
}
