//! Additional cancellation check at handoff. Never grants editor permissions.
//! A guard belongs to the desktop turn, not to the tool arguments or a plugin.
use rusqlite::{params, Connection, OpenFlags};
use serde::Deserialize;
use std::{path::PathBuf, time::Duration};

const STOPPED: &str = "Рой не подтвердил действующее поручение. Команда не передана редактору.";

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Guard {
    operation_id: String,
    project_id: String,
}

// Single SQLite snapshot. The same random ID may never represent two
// assignments, even if one of them has already been stopped.
const CHECK: &str = r#"
WITH binding AS (
    SELECT g.owner, o.project,
           g.state='active' AND g.phase='steps' AND o.remote=1
           AND g.project=o.project AND o.attempt=s.attempts
           AND o.lease_until>?3 AND o.goal_epoch=coalesce(e.epoch,0)
           AND NOT EXISTS (SELECT 1 FROM roy_operations newer
                           WHERE newer.goal=o.goal AND newer.seq=o.seq AND newer.serial>o.serial)
           AND ((o.phase='publishing' AND s.state='sending' AND o.job IS NULL AND s.job IS NULL)
                OR (o.phase IN ('pending','unknown') AND s.state=o.phase
                    AND o.job=?1 AND s.job=?1)) AS live
      FROM roy_operations o
      JOIN goals g ON g.id=o.goal
      JOIN steps s ON s.goal=o.goal AND s.seq=o.seq
      LEFT JOIN roy_epochs e ON e.goal=o.goal
     WHERE o.operation_id=?1
    UNION ALL
    SELECT owner, project, receipt_until>?3 AND
           ((state='sending' AND job IS NULL) OR (state='pending' AND job=?1)
            OR (state='unknown' AND (job IS NULL OR job=?1)))
      FROM work WHERE operation_id=?1
)
SELECT count(*)=1 AND coalesce(min(live AND project=?2
       AND CAST(owner AS TEXT)=(SELECT v FROM meta WHERE k='owner')
       AND EXISTS (SELECT 1 FROM json_each((SELECT v FROM meta WHERE k='rights'))
                   WHERE key=?2 AND value='submit')),0) FROM binding
"#;

impl Guard {
    fn allowed(&self) -> Option<bool> {
        if self.project_id.is_empty()
            || self.operation_id.len() != 32
            || !self
                .operation_id
                .bytes()
                .all(|c| c.is_ascii_hexdigit() && !c.is_ascii_uppercase())
        {
            return None;
        }
        let path =
            PathBuf::from(std::env::var_os("LOCALAPPDATA")?).join("StreamXR/Roy/roy.sqlite3");
        if !path.is_absolute() {
            return None;
        }
        let db = Connection::open_with_flags(path, OpenFlags::SQLITE_OPEN_READ_ONLY).ok()?;
        db.busy_timeout(Duration::from_millis(50)).ok()?;
        let now = std::time::UNIX_EPOCH.elapsed().ok()?.as_secs() as i64;
        db.query_row(
            CHECK,
            params![self.operation_id, self.project_id, now],
            |row| row.get(0),
        )
        .ok()
    }

    pub fn check(&self) -> Result<(), String> {
        if self.allowed() == Some(true) {
            Ok(())
        } else {
            Err(STOPPED.into())
        }
    }
}
