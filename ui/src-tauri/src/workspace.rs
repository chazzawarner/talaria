//! Finds recorded runs and scenarios, and starts the library's own command line.
//! Nothing here computes or changes a recorded value.

use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value, json};
use ts_rs::TS;

#[derive(Debug, Serialize, TS)]
#[ts(export, export_to = "../../src/bindings/")]
pub struct RunSummary {
    pub id: String,
    pub name: String,
    pub description: String,
    /// Which problem it was, or none for a landing, which has its own file format.
    pub problem: Option<String>,
    /// Empty where the problem uses no guidance.
    pub algorithm: String,
    pub outcome: String,
    /// What the record says. The interface decides the verdict from all of these together.
    pub passed: bool,
    pub checks_total: u32,
    pub checks_failed: u32,
    pub created_utc: Option<String>,
    /// Set when the record could not be read; the other fields are then empty.
    pub error: Option<String>,
}

impl RunSummary {
    /// The same rule as `judge` in record.ts: doubt is a failure.
    pub fn sound(&self) -> bool {
        self.error.is_none() && self.passed && self.checks_total > 0 && self.checks_failed == 0
    }
}

/// One scenario flown many times, by `talaria campaign`.
#[derive(Debug, Serialize, TS)]
#[ts(export, export_to = "../../src/bindings/")]
pub struct CampaignSummary {
    pub id: String,
    pub name: String,
    pub runs: u32,
    pub passed: u32,
    pub created_utc: Option<String>,
    /// Set when the record could not be read; the other fields are then empty.
    pub error: Option<String>,
}

#[derive(Debug, Serialize, TS)]
#[ts(export, export_to = "../../src/bindings/")]
pub struct Listing {
    pub root: String,
    pub runs: Vec<RunSummary>,
    pub campaigns: Vec<CampaignSummary>,
    /// File names inside `scenarios/`.
    pub scenarios: Vec<String>,
}

#[derive(Debug, Serialize, TS)]
#[ts(export, export_to = "../../src/bindings/")]
pub struct RunResult {
    /// The run that was recorded, or none if the library stopped before recording one.
    pub id: Option<String>,
    pub output: String,
}

#[derive(Deserialize)]
struct Head {
    scenario: Named,
    #[serde(default)]
    problem: Option<String>,
    guidance: Option<Algorithm>,
    outcome: String,
    passed: bool,
    checks: Vec<Checked>,
}
#[derive(Deserialize)]
struct Named {
    name: String,
    #[serde(default)]
    description: String,
}
#[derive(Deserialize)]
struct Algorithm {
    algorithm: String,
}
#[derive(Deserialize)]
struct Checked {
    passed: bool,
}
#[derive(Deserialize)]
struct CampaignHead {
    campaign: Named,
    summary: Tally,
}
#[derive(Deserialize)]
struct Tally {
    runs: u32,
    passed: u32,
}
#[derive(Deserialize)]
struct Manifest {
    created_utc: String,
}

pub struct Workspace {
    pub root: PathBuf,
}

impl Workspace {
    /// `TALARIA_ROOT`, else the nearest folder above the current one that holds `scenarios/`,
    /// else the checkout this program was built from.
    pub fn find() -> Self {
        let named = std::env::var_os("TALARIA_ROOT").map(PathBuf::from);
        let above = std::env::current_dir().ok().and_then(|d| {
            d.ancestors()
                .find(|p| p.join("scenarios").is_dir() && p.join("pyproject.toml").is_file())
                .map(Path::to_path_buf)
        });
        let built = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
        let root = named.or(above).unwrap_or(built);
        Self { root: root.canonicalize().unwrap_or(root) }
    }

    pub fn list(&self) -> Listing {
        let recorded = names(&self.root.join("runs"));
        let mut campaigns: Vec<_> = recorded
            .iter()
            .filter(|id| self.campaign(id).is_file())
            .map(|id| self.campaign_summary(id.clone()))
            .collect();
        campaigns.sort_by(|a, b| b.created_utc.cmp(&a.created_utc).then(a.id.cmp(&b.id)));
        let mut runs: Vec<_> = recorded
            .into_iter()
            .filter(|id| self.record(id).is_file())
            .map(|id| self.summary(id))
            .collect();
        runs.sort_by(|a, b| b.created_utc.cmp(&a.created_utc).then(a.id.cmp(&b.id)));
        let mut scenarios = names(&self.root.join("scenarios"));
        scenarios.retain(|n| n.ends_with(".yaml") || n.ends_with(".yml"));
        scenarios.sort();
        Listing { root: self.root.display().to_string(), runs, campaigns, scenarios }
    }

    fn record(&self, id: &str) -> PathBuf {
        self.root.join("runs").join(id).join("run.json")
    }

    fn campaign(&self, id: &str) -> PathBuf {
        self.root.join("runs").join(id).join("campaign.json")
    }

    fn campaign_summary(&self, id: String) -> CampaignSummary {
        let head = std::fs::read_to_string(self.campaign(&id))
            .map_err(|e| e.to_string())
            .and_then(|s| serde_json::from_str::<CampaignHead>(&s).map_err(|e| e.to_string()));
        let created_utc = created(&self.campaign(&id));
        match head {
            Ok(h) => CampaignSummary {
                id,
                name: h.campaign.name,
                runs: h.summary.runs,
                passed: h.summary.passed,
                created_utc,
                error: None,
            },
            Err(error) => {
                CampaignSummary { name: id.clone(), id, runs: 0, passed: 0, created_utc, error: Some(error) }
            }
        }
    }

    pub fn open_campaign(&self, id: &str) -> Result<String, String> {
        self.known(id)?;
        std::fs::read_to_string(self.campaign(id)).map_err(|e| e.to_string())
    }

    /// Flies one run of a campaign again, alone, and records it in full.
    pub fn member(&self, id: &str, index: u32) -> Result<RunResult, String> {
        self.known(id)?;
        self.recording(self.library("member", Some(&self.campaign(id)), &json!({ "index": index }).to_string())?)
    }

    /// What the library says of a record's inputs, as JSON.
    pub fn describe(&self, inputs: &Value) -> Result<String, String> {
        printed(self.library("describe", None, &inputs.to_string())?)
    }

    /// Only names that are in `runs/`, so that no path can lead outside it.
    fn known(&self, id: &str) -> Result<(), String> {
        if names(&self.root.join("runs")).iter().any(|n| n == id) {
            Ok(())
        } else {
            Err(format!("no run named {id}"))
        }
    }

    fn summary(&self, id: String) -> RunSummary {
        let head = std::fs::read_to_string(self.record(&id))
            .map_err(|e| e.to_string())
            .and_then(|s| serde_json::from_str::<Head>(&s).map_err(|e| e.to_string()));
        let created_utc = created(&self.record(&id));
        match head {
            Ok(h) => RunSummary {
                id,
                name: h.scenario.name,
                description: h.scenario.description,
                problem: h.problem,
                algorithm: h.guidance.map(|g| g.algorithm).unwrap_or_default(),
                outcome: h.outcome,
                passed: h.passed,
                checks_total: h.checks.len() as u32,
                checks_failed: h.checks.iter().filter(|c| !c.passed).count() as u32,
                created_utc,
                error: None,
            },
            Err(error) => RunSummary {
                name: id.clone(),
                id,
                description: String::new(),
                problem: None,
                algorithm: String::new(),
                outcome: String::new(),
                passed: false,
                checks_total: 0,
                checks_failed: 0,
                created_utc,
                error: Some(error),
            },
        }
    }

    pub fn open(&self, id: &str) -> Result<String, String> {
        self.known(id)?;
        std::fs::read_to_string(self.record(id)).map_err(|e| e.to_string())
    }

    /// A scenario file, its vehicle if it has one, and the library's own schema, as JSON.
    pub fn scenario(&self, scenario: &str) -> Result<String, String> {
        printed(self.library("show", Some(&self.listed(scenario)?), "")?)
    }

    fn listed(&self, scenario: &str) -> Result<PathBuf, String> {
        if self.list().scenarios.iter().any(|n| n == scenario) {
            Ok(Path::new("scenarios").join(scenario))
        } else {
            Err(format!("no scenario named {scenario}"))
        }
    }

    /// Runs a scenario with some values changed. With none changed it records exactly what
    /// `talaria run` does. Takes as long as the scenario takes.
    pub fn run(
        &self,
        scenario: &str,
        guidance: Option<&str>,
        changes: &Map<String, Value>,
    ) -> Result<RunResult, String> {
        let request = json!({ "guidance": guidance, "changes": changes }).to_string();
        self.recording(self.library("run", Some(&self.listed(scenario)?), &request)?)
    }

    fn recording(&self, done: Output) -> Result<RunResult, String> {
        let stdout = String::from_utf8_lossy(&done.stdout);
        let output = format!("{stdout}{}", String::from_utf8_lossy(&done.stderr));
        Ok(RunResult { id: recorded(&stdout), output })
    }

    fn library(&self, action: &str, file: Option<&Path>, input: &str) -> Result<Output, String> {
        let mut child = Command::new(uv())
            .current_dir(&self.root)
            .args(["run", "python", "-c", include_str!("library.py"), action])
            .args(file)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .map_err(|e| format!("could not start uv: {e}"))?;
        // If the program ended early, its own message says why; a write error would hide it.
        let _ = child.stdin.take().map(|mut pipe| pipe.write_all(input.as_bytes()));
        child.wait_with_output().map_err(|e| e.to_string())
    }
}

fn printed(done: Output) -> Result<String, String> {
    if done.status.success() {
        Ok(String::from_utf8_lossy(&done.stdout).into_owned())
    } else {
        Err(String::from_utf8_lossy(&done.stderr).into_owned())
    }
}

/// When a record was made, by the manifest beside it.
fn created(record: &Path) -> Option<String> {
    let text = std::fs::read_to_string(record.with_file_name("manifest.json")).ok()?;
    serde_json::from_str::<Manifest>(&text).ok().map(|m| m.created_utc)
}

/// The run folder named on the library's last line. Its exit code cannot tell a failed run,
/// which has a record worth opening, from a crash in Python, which has none.
fn recorded(stdout: &str) -> Option<String> {
    let path = stdout.lines().rev().find_map(|l| l.strip_prefix("artefacts "))?;
    Some(Path::new(path.trim()).file_name()?.to_str()?.to_owned())
}

/// Apps started from Finder do not get the shell's PATH.
fn uv() -> PathBuf {
    let home = std::env::var_os("HOME").map(PathBuf::from).unwrap_or_default();
    [home.join(".local/bin/uv"), "/opt/homebrew/bin/uv".into(), "/usr/local/bin/uv".into()]
        .into_iter()
        .find(|p| p.is_file())
        .unwrap_or_else(|| "uv".into())
}

fn names(dir: &Path) -> Vec<String> {
    std::fs::read_dir(dir)
        .into_iter()
        .flatten()
        .flatten()
        .filter_map(|e| e.file_name().into_string().ok())
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn workspace() -> (tempfile::TempDir, Workspace) {
        let dir = tempfile::tempdir().unwrap();
        for (id, body) in [
            ("good", r#"{"scenario":{"name":"a"},"guidance":{"algorithm":"g"},"outcome":"target_reached","passed":true,"checks":[{"passed":true}],"telemetry":{"x":[1]}}"#),
            ("bad", r#"{"scenario":{"name":"b"},"guidance":{"algorithm":"g"},"outcome":"crashed","passed":false,"checks":[{"passed":true},{"passed":false}]}"#),
            ("dock", r#"{"schema":"talaria.record/1","problem":"docking","scenario":{"name":"d"},"guidance":null,"outcome":"docked","passed":true,"checks":[{"passed":true}]}"#),
            ("torn", r#"{"scenario":{"na"#),
        ] {
            let run = dir.path().join("runs").join(id);
            std::fs::create_dir_all(&run).unwrap();
            std::fs::write(run.join("run.json"), body).unwrap();
        }
        for (id, body) in [
            ("many", r#"{"campaign":{"name":"m"},"summary":{"runs":20,"passed":19},"runs":[]}"#),
            ("half", r#"{"campaign":"#),
        ] {
            let folder = dir.path().join("runs").join(id);
            std::fs::create_dir_all(&folder).unwrap();
            std::fs::write(folder.join("campaign.json"), body).unwrap();
        }
        std::fs::create_dir_all(dir.path().join("scenarios")).unwrap();
        std::fs::write(dir.path().join("scenarios/s.yaml"), "").unwrap();
        std::fs::write(dir.path().join("secret.json"), "{}").unwrap();
        let root = dir.path().to_path_buf();
        (dir, Workspace { root })
    }

    #[test]
    fn lists_every_record_and_marks_the_unreadable_one() {
        let (_dir, w) = workspace();
        let l = w.list();
        assert_eq!(l.scenarios, ["s.yaml"]);
        let by = |id: &str| l.runs.iter().find(|r| r.id == id).unwrap();
        assert!(by("good").passed && by("good").error.is_none());
        assert_eq!((by("bad").checks_failed, by("bad").checks_total), (1, 2));
        assert_eq!((by("dock").problem.as_deref(), by("dock").error.as_deref()), (Some("docking"), None));
        assert!(by("torn").error.is_some() && !by("torn").passed);
        assert_eq!(["good", "bad", "dock", "torn"].map(|id| by(id).sound()), [true, false, true, false]);
    }

    #[test]
    fn campaigns_are_listed_apart_from_runs() {
        let (_dir, w) = workspace();
        let l = w.list();
        assert!(l.runs.iter().all(|r| r.id != "many" && r.id != "half"));
        let by = |id: &str| l.campaigns.iter().find(|c| c.id == id).unwrap();
        assert_eq!((by("many").runs, by("many").passed, by("many").error.is_none()), (20, 19, true));
        assert!(by("half").error.is_some());
        assert!(w.open_campaign("many").is_ok());
        assert!(w.open_campaign("../many").is_err() && w.open_campaign("good").is_err());
    }

    #[test]
    fn opens_only_listed_runs() {
        let (_dir, w) = workspace();
        assert!(w.open("good").is_ok());
        assert!(w.open("../secret.json").is_err());
        assert!(w.open("good/../bad").is_err());
        assert!(w.run("../secret.json", None, &Map::new()).is_err());
    }

    #[test]
    fn a_crash_in_the_library_has_no_run() {
        assert_eq!(recorded("outcome   x: FAIL\nartefacts runs/a-b-1\n").as_deref(), Some("a-b-1"));
        assert_eq!(recorded("Traceback (most recent call last):\n"), None);
    }

    /// Needs the repository's Python environment, like every run does.
    #[test]
    fn the_library_shows_a_scenario_and_refuses_a_bad_change() {
        let repo = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..").canonicalize().unwrap();
        let w = Workspace { root: repo };
        let shown: Value = serde_json::from_str(&w.scenario("mars_descent.yaml").unwrap()).unwrap();
        assert_eq!(shown["files"]["scenario"]["name"], "mars_descent");
        assert!(shown["schema"]["vehicle"]["properties"]["engine"].is_object());
        let dock: Value = serde_json::from_str(&w.scenario("docking.yaml").unwrap()).unwrap();
        assert!(dock["schema"]["scenario"]["properties"]["chaser"].is_object());
        assert_eq!((&dock["files"]["vehicle"], &dock["algorithms"]), (&Value::Null, &json!([])));
        let asked = w.describe(&json!({ "scenario": dock["files"]["scenario"] })).unwrap();
        assert_eq!(serde_json::from_str::<Value>(&asked).unwrap()["problem"], "docking");
        let changes = json!({ "scenario.chaser.mass_kg": -1 });
        let refused = w.run("docking.yaml", None, changes.as_object().unwrap()).unwrap();
        assert_eq!(refused.output.trim(), "chaser.mass_kg: Input should be greater than 0");
        let changes = json!({ "scenario.truth.thrust_scale": -1 });
        let refused = w.run("mars_descent.yaml", None, changes.as_object().unwrap()).unwrap();
        assert_eq!(refused.id, None);
        assert_eq!(refused.output.trim(), "truth.thrust_scale: Input should be greater than 0");
    }
}
