//! The run artefact (`talaria.run/1`) and time interpolation. No Bevy, no physics.

use serde::Deserialize;

pub const SCHEMA: &str = "talaria.run/1";

pub type Enu = [f64; 3];

#[derive(Deserialize)]
pub struct Run {
    pub scenario: Scenario,
    pub vehicle: Vehicle,
    pub outcome: String,
    pub passed: bool,
    pub guidance: Guidance,
    pub telemetry: Telemetry,
}

#[derive(Deserialize)]
pub struct Scenario {
    pub name: String,
    pub target: Target,
    pub constraints: Constraints,
}

#[derive(Deserialize)]
pub struct Target {
    pub position_m: Enu,
}

#[derive(Deserialize)]
pub struct Constraints {
    pub glide_slope_half_angle_deg: Option<f64>,
}

#[derive(Deserialize)]
pub struct Vehicle {
    pub id: String,
    pub dry_mass_kg: f64,
    pub engine: Engine,
    pub visual: Visual,
}

#[derive(Deserialize)]
pub struct Engine {
    pub max_thrust_n: f64,
}

#[derive(Deserialize)]
pub struct Visual {
    pub body_radius_m: f64,
    pub body_height_m: f64,
}

#[derive(Deserialize)]
pub struct Guidance {
    pub algorithm: String,
    pub status: String,
    pub reference: Option<Reference>,
}

#[derive(Deserialize)]
pub struct Reference {
    pub position_m: Vec<Enu>,
}

/// Row k holds the state at `time_s[k]` and the force applied from there to row k+1.
/// The last row is the final state with the engine off. Empty when nothing was flown.
#[derive(Deserialize, Default)]
#[serde(default)]
pub struct Telemetry {
    pub time_s: Vec<f64>,
    pub position_m: Vec<Enu>,
    pub velocity_m_s: Vec<Enu>,
    pub mass_kg: Vec<f64>,
    pub applied_force_n: Vec<Enu>,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Sample {
    pub position: Enu,
    pub velocity: Enu,
    pub mass: f64,
    pub force: Enu,
}

fn lerp(a: f64, b: f64, w: f64) -> f64 {
    a + (b - a) * w
}

fn lerp3(a: Enu, b: Enu, w: f64) -> Enu {
    std::array::from_fn(|i| lerp(a[i], b[i], w))
}

pub fn norm(v: Enu) -> f64 {
    v.iter().map(|c| c * c).sum::<f64>().sqrt()
}

impl Run {
    pub fn parse(text: &str) -> Result<Self, String> {
        #[derive(Deserialize)]
        struct Header {
            schema: String,
        }
        // Check the version first so an old file says so, rather than "missing field".
        let header: Header = serde_json::from_str(text).map_err(|e| format!("not a run: {e}"))?;
        if header.schema != SCHEMA {
            return Err(format!(
                "schema {:?}, this viewer reads {SCHEMA:?}",
                header.schema
            ));
        }
        let run: Run = serde_json::from_str(text).map_err(|e| e.to_string())?;
        let t = &run.telemetry;
        let n = t.time_s.len();
        if n < 2 {
            return Err(format!(
                "nothing was flown (outcome {:?}, guidance {:?})",
                run.outcome, run.guidance.status
            ));
        }
        let lengths = [
            t.position_m.len(),
            t.velocity_m_s.len(),
            t.mass_kg.len(),
            t.applied_force_n.len(),
        ];
        if lengths.iter().any(|&l| l != n) {
            return Err("telemetry columns differ in length".into());
        }
        if t.time_s.windows(2).any(|w| w[1] <= w[0]) {
            return Err("telemetry time does not increase".into());
        }
        Ok(run)
    }

    pub fn duration(&self) -> f64 {
        *self.telemetry.time_s.last().expect("checked in parse")
    }

    /// State interpolated linearly between rows, force held; clamped to the recorded span.
    pub fn sample(&self, time: f64) -> Sample {
        let t = &self.telemetry;
        let last = t.time_s.len() - 1;
        let time = time.clamp(t.time_s[0], t.time_s[last]);
        let k = t.time_s.partition_point(|&x| x <= time).saturating_sub(1);
        if k >= last {
            return Sample {
                position: t.position_m[last],
                velocity: t.velocity_m_s[last],
                mass: t.mass_kg[last],
                force: t.applied_force_n[last],
            };
        }
        let w = (time - t.time_s[k]) / (t.time_s[k + 1] - t.time_s[k]);
        Sample {
            position: lerp3(t.position_m[k], t.position_m[k + 1], w),
            velocity: lerp3(t.velocity_m_s[k], t.velocity_m_s[k + 1], w),
            mass: lerp(t.mass_kg[k], t.mass_kg[k + 1], w),
            force: t.applied_force_n[k],
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn text(schema: &str, times: &str) -> String {
        format!(
            r#"{{"schema":"{schema}","outcome":"target_reached","passed":true,
            "scenario":{{"name":"t","target":{{"position_m":[0,0,0]}},
              "constraints":{{"glide_slope_half_angle_deg":null}},"extra":1}},
            "vehicle":{{"id":"v","dry_mass_kg":1,"engine":{{"max_thrust_n":10}},
              "visual":{{"body_radius_m":1,"body_height_m":1}}}},
            "guidance":{{"algorithm":"g","status":"solved","reference":null}},
            "telemetry":{{"time_s":{times},
              "position_m":[[0,0,10],[2,0,6],[2,0,0]],
              "velocity_m_s":[[1,0,-2],[0,0,-4],[0,0,0]],
              "mass_kg":[4,3,2],
              "applied_force_n":[[0,0,8],[0,0,9],[0,0,0]]}}}}"#
        )
    }

    #[test]
    fn interpolates_state_and_holds_force() {
        let run = Run::parse(&text(SCHEMA, "[0,2,3]")).unwrap();
        let s = run.sample(1.0);
        assert_eq!(s.position, [1.0, 0.0, 8.0]);
        assert_eq!(s.mass, 3.5);
        assert_eq!(s.force, [0.0, 0.0, 8.0]);
        assert_eq!(run.sample(2.0).force, [0.0, 0.0, 9.0]);
        assert_eq!(run.sample(99.0).position, [2.0, 0.0, 0.0]);
        assert_eq!(run.sample(-1.0).position, [0.0, 0.0, 10.0]);
    }

    #[test]
    fn refuses_other_schemas_and_broken_telemetry() {
        let error = |s: String| Run::parse(&s).err().unwrap();
        assert!(error(text("talaria.run/2", "[0,2,3]")).contains("schema"));
        assert!(error(text(SCHEMA, "[0,2]")).contains("length"));
        assert!(error(text(SCHEMA, "[0,2,2]")).contains("increase"));
        let grounded = text(SCHEMA, "[]");
        let start = grounded.find(r#""telemetry":"#).unwrap();
        let grounded = format!("{}\"telemetry\":{{}}}}", &grounded[..start]);
        assert!(error(grounded).contains("nothing was flown"));
    }
}
