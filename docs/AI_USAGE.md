# AI usage

## Which AI tools you used, and for which phase

We used Anthropic's Claude.

It assisted us in making the plan and in working out how to fill in this project. We left everything related to testing to it. It also helped with things like what kind of vibe the code should have when turning the lectures and notes into code. It is hard to work while watching the ppt lectures in real time, so we made summary notes, which doubled as exam study, and worked from those.

We also asked it for help from semantic analysis onward. It drafted parts of the semantic analysis, and of the stages after it: TAC generation and optimization, evaluation into the high-level IR, HIR optimization, and the lowering to the low-level IR. It drafted the pass scaffolding and the boilerplate for the optimization rules, and wrote the checks that compare the two paths into the HIR (evaluating the AST directly versus executing the TAC) to confirm they agree. The semantics of each stage still came from `SPEC.md`; we reviewed and rewrote what it produced.

## One example where the AI was helpful

It was very effective for writing test files. Generating things like mock data is a really tedious job, and so on. It also helps with generating boilerplate code. Building the cli or the things under tools/ is not very useful for me to do myself, so...

## One example where the AI was wrong, and what you did about it

It likes hardcoding too much, and the code quality dropped a lot. It also writes comments too often. And, how to put it, structurally it does not make good use of object orientation: it plasters plain functions everywhere and looks like it is just rushing to get an implementation out. I felt this a lot when implementing LALR, and I had to rewrite the code so that it is divided into layers, abstracted, and uses object orientation well.

## How you tested your compiler (what you wrote by hand, what you generated)

We did not write the test code ourselves; the AI (Claude) wrote and ran all of it.

| Method | What it checks | Location |
| ------ | -------------- | -------- |
| Unit tests (pytest) | automata, lexer, LR item and table, LR driver, parser | `tests/unit/` |
| Comparison with the examples in the design document | whether the parse tree and error messages match `SPEC.md` character for character | `test_parser.py` |
| Random input (Hypothesis) | whether it never crashes regardless of the input, and whether our hand-made regex engine gives the same result as Python `re` | lexer, scanner, subset, thompson, parser |
| Extreme input | parentheses nested 10,000 deep, thousands of lines | `test_parser.py`, `test_lr_driver.py` |
| Error code examples | whether the codes in `errors.md` are actually produced | `tests/golden/errors/` |
| Static checks | ruff, pyrefly strict, vulture. ruff and pyrefly run in the commit hook | `.githooks/` |

## Two files you can explain line by line. I may pick one of them

- `src/clef/check/symbols.py`
- any of `lexer/`, `grammar/`, `parser/`, `automata/`
