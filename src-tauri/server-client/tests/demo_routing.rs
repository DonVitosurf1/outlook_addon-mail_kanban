// Eigenes Testprogramm: Prozessumgebung und Serverinstanz gehören nur diesem Test.
#[path = "../../src/outlook_source.rs"]
mod outlook_source;

use std::{env, path::Path};

#[test]
fn demo_stays_on_server_after_start_failure_and_timeout() {
    let script =
        Path::new(env!("CARGO_MANIFEST_DIR")).join("../../outlook-server/mailboard_server.py");
    env::set_var("MAILBOARD_OUTLOOK_SERVER", "1");
    env::set_var("MAILBOARD_SERVER_DEMO", "1");
    env::set_var("MAILBOARD_SERVER_SCRIPT", script.with_extension("missing"));
    outlook_source::try_start();
    assert!(
        outlook_source::use_server(),
        "Startfehler darf den Helfer nicht freigeben"
    );
    assert!(outlook_source::call(vec!["--folders".into()])
        .unwrap_err()
        .contains("Demo-Server"));

    env::set_var("MAILBOARD_SERVER_SCRIPT", script);
    env::set_var("MAILBOARD_SERVER_TIMEOUT", "1");
    outlook_source::try_start();
    assert!(outlook_source::call(vec!["--folders".into()])
        .unwrap()
        .contains("Posteingang"));
    assert!(outlook_source::call(vec!["--sleep".into(), "3000".into()]).is_err());
    assert!(
        outlook_source::use_server(),
        "Timeout darf den Helfer nicht freigeben"
    );
    assert!(outlook_source::call(vec!["--folders".into()])
        .unwrap_err()
        .contains("Demo-Server"));

    env::remove_var("MAILBOARD_SERVER_DEMO");
    assert!(
        !outlook_source::use_server(),
        "Im Echtbetrieb bleibt der Rückfall möglich"
    );
    outlook_source::shutdown();
}
