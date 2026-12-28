use crate::CONTEXT_LINES;
use crate::edits::{self, Edit, Kind};
use crate::output::Output;

pub fn write(old: &str, new: &str, output: &mut Output) -> bool {
    let (old, new, skipped) = window(old, new);
    let edits = edits::between(&crate::lines(old), &crate::lines(new));
    write_with(&edits, skipped, |parts| output.line(parts))
}

pub fn lines(edits: &[Edit]) -> Vec<String> {
    let mut out = Vec::new();
    write_with(edits, 0, |parts| {
        out.push(parts.concat());
        true
    });
    out
}

fn write_with(edits: &[Edit], skipped: usize, mut emit: impl FnMut(&[&str]) -> bool) -> bool {
    let mut changed = edits.iter().enumerate().filter(|(_, edit)| edit.0 != Kind::Same).map(|(index, _)| index);
    let Some(mut first) = changed.next() else { return true };
    let mut line = Lines { old: 1 + skipped, new: 1 + skipped, at: 0 };
    loop {
        let mut last = first;
        let next = changed.find(|&index| {
            let apart = index - last > 2 * CONTEXT_LINES + 1;
            if !apart {
                last = index;
            }
            apart
        });
        let start = first.saturating_sub(CONTEXT_LINES);
        let end = edits.len().min(last + CONTEXT_LINES + 1);
        line.skip_to(edits, start);
        if !hunk(&edits[start..end], &line, &mut emit) {
            return false;
        }
        match next {
            Some(index) => first = index,
            None => return true,
        }
    }
}

struct Lines {
    old: usize,
    new: usize,
    at: usize,
}

impl Lines {
    fn skip_to(&mut self, edits: &[Edit], end: usize) {
        for edit in &edits[self.at..end] {
            self.old += usize::from(edit.0 != Kind::Added);
            self.new += usize::from(edit.0 != Kind::Removed);
        }
        self.at = end;
    }
}

fn hunk(edits: &[Edit], line: &Lines, emit: &mut impl FnMut(&[&str]) -> bool) -> bool {
    let old = edits.iter().filter(|edit| edit.0 != Kind::Added).count();
    let new = edits.iter().filter(|edit| edit.0 != Kind::Removed).count();
    emit(&[&format!("@@ -{},{old} +{},{new} @@", line.old, line.new)])
        && edits.iter().all(|&(kind, text)| {
            let mark = match kind {
                Kind::Same => " ",
                Kind::Removed => "-",
                Kind::Added => "+",
            };
            emit(&[mark, text])
        })
}

fn window<'a>(old: &'a str, new: &'a str) -> (&'a str, &'a str, usize) {
    const BLOCK: usize = 64;
    let (a, b) = (old.as_bytes(), new.as_bytes());
    let prefix =
        a.as_chunks::<BLOCK>().0.iter().zip(b.as_chunks::<BLOCK>().0).take_while(|(l, r)| l == r).count() * BLOCK;
    let matched = prefix + a[prefix..].iter().zip(&b[prefix..]).take_while(|(l, r)| l == r).count();
    let mut breaks = a[..matched].iter().enumerate().rev().filter_map(|(i, &c)| (c == b'\n').then_some(i + 1));
    let line = breaks.next().unwrap_or(0);
    let start = breaks.nth(CONTEXT_LINES - 1).unwrap_or(0);
    let skipped = a[..start].iter().filter(|&&c| c == b'\n').count();
    let suffix =
        a[line..].rchunks_exact(BLOCK).zip(b[line..].rchunks_exact(BLOCK)).take_while(|(l, r)| l == r).count() * BLOCK;
    let common = &a[a.len() - suffix..];
    let end = common.iter().enumerate().filter(|&(_, &c)| c == b'\n').nth(CONTEXT_LINES);
    let cut = match end {
        Some((offset, _)) if !edits::is_same(first(&old[line..]), first(&new[line..])) => suffix - offset,
        _ => 0,
    };
    (&old[start..old.len() - cut], &new[start..new.len() - cut], skipped)
}

fn first(text: &str) -> &str {
    text.split_once('\n').map_or(text, |(line, _)| line)
}
