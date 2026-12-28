use telegram_source_diff::{MAX_OUTPUT, unified};

fn diff(old: &str, new: &str) -> String {
    unified(&[("main.loom", old.as_bytes())], &[("main.loom", new.as_bytes())]).expect("an ASCII path")
}

fn marked(old: &str, new: &str) -> String {
    diff(old, new).lines().skip(3).map(|line| format!("{line};")).collect()
}

#[test]
fn hunks_with_context_and_files_that_come_and_go() {
    let old: [(&str, &[u8]); 2] = [("documents/main.loom", b"a\nb\nc\nd\ne\nf\ng\nh\n"), ("assets/icon.png", &[1, 2])];
    let new: [(&str, &[u8]); 3] =
        [("documents/main.loom", b"a\nb\nc\nD\ne\nf\ng\nh\n"), ("l10n/en.json", b"{}"), ("signature.json", b"x")];
    let expected = "Binary assets/icon.png removed\n--- a/documents/main.loom\n+++ b/documents/main.loom\n@@ -1,7 +1,7 @@\n a\n b\n c\n-d\n+D\n e\n f\n g\n--- /dev/null\n+++ b/l10n/en.json\n@@ -1,0 +1,1 @@\n+{}";
    assert_eq!(unified(&old, &new).as_deref(), Some(expected));
    assert_eq!(unified(&old, &old).as_deref(), Some(""));
}

#[test]
fn a_removed_line_comes_before_an_added_line() {
    assert_eq!(marked("a\nb", "b\na"), "-a; b;+a;");
    assert_eq!(marked("a", "b"), "-a;+b;");
}

#[test]
fn a_line_with_the_same_letters_in_another_form_is_the_same() {
    assert_eq!(marked("x\ncaf\u{e9}\ny", "z\ncafe\u{301}\nw"), "-x;+z; caf\u{e9};-y;+w;");
}

#[test]
fn lines_with_a_carriage_return_are_split_on_every_system() {
    assert_eq!(marked("a\r\nb\r\nc", "a\r\nB\r\nc"), " a\r;-b\r;+B\r; c;".replace('\r', ""));
    assert_eq!(diff("a\nb", "a\r\nb").split('\n').skip(3).collect::<Vec<_>>(), ["-a", "+a\r", " b"]);
}

#[test]
fn distant_changes_give_separate_hunks() {
    let old: Vec<String> = (1..=30).map(|number| format!("line {number}")).collect();
    let mut new = old.clone();
    new[4] = "changed 5".into();
    new.remove(24);
    let answer = diff(&old.join("\n"), &new.join("\n"));
    let heads: Vec<&str> = answer.lines().filter(|line| line.starts_with("@@")).collect();
    assert_eq!(heads, ["@@ -2,7 +2,7 @@", "@@ -22,7 +22,6 @@"]);
}

#[test]
fn a_very_large_rewrite_is_replaced_as_a_whole_and_the_output_is_cut() {
    let lines = |word: &str, count| (0..count).map(|number| format!("{word} {number}")).collect::<Vec<_>>().join("\n");
    let answer = diff(&lines("old", 1001), &lines("new", 1000));
    assert_eq!(answer.lines().filter(|line| line.starts_with("-old")).count(), 1001);
    let cut = diff("", &"long line\n".repeat(100_000));
    assert!(cut.len() <= MAX_OUTPUT + 4 && cut.ends_with("\n…"));
}

#[test]
fn a_path_that_no_package_admits_is_refused() {
    assert_eq!(unified(&[("caf\u{e9}", b"a")], &[]), None);
}

#[test]
fn short_changes_in_a_long_file_keep_their_context_and_line_numbers() {
    let old: Vec<String> = (1..=240).map(|i| format!("label {i}")).collect();
    let mut new = old.clone();
    new[99] = "changed".into();
    new.insert(120, "added".into());
    let answer = diff(&old.join("\n"), &new.join("\n"));
    let first =
        "@@ -97,7 +97,7 @@\n label 97\n label 98\n label 99\n-label 100\n+changed\n label 101\n label 102\n label 103";
    let second = "@@ -118,6 +118,7 @@\n label 118\n label 119\n label 120\n+added\n label 121\n label 122\n label 123";
    assert_eq!(answer, format!("--- a/main.loom\n+++ b/main.loom\n{first}\n{second}"));
}

#[test]
fn equivalent_spellings_still_match_at_the_front_of_repeated_lines() {
    let repeated = "\nrow".repeat(100);
    let old = format!("é{repeated}");
    let new = format!("e\u{301}{repeated}\nrow");
    assert!(diff(&old, &new).ends_with("@@ -99,3 +99,4 @@\n row\n row\n row\n+row"));
}
