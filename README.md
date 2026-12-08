# Clef

Clef는 음악 DSL 컴파일러입니다. 코드로 작성한 악보의 타입, 마디 길이, 악기 음역을 검사하고 MIDI 이벤트에 대응하는 IR을 출력합니다.

[@rhseung](https://github.com/rhseung) [@hoony6134](https://github.com/hoony6134)

## 실행

[mise](https://mise.jdx.dev)가 필요합니다. 처음 한 번 아래 명령으로 설치합니다.

```sh
mise install
mise run setup
```

컴파일러는 다음과 같이 실행합니다.

```sh
./run.sh --phase lex examples/canon.clef
```

| `--phase` | 출력 |
| --------- | ---- |
| `lex` | 토큰 |
| `parse` | 파스 트리 |
| `sema` | 이름과 타입 목록 |
| `ir` | IR |

`-O0`을 붙이면 최적화를 끄고, IR은 같습니다. 오류는 `file:line:column: error[CODE]: message` 한 줄로 stderr에 출력하며 code의 목록은 [docs/errors.md](docs/errors.md)에 있습니다.

| 종료 코드 | 뜻 |
| --------- | -- |
| 0 | 성공 |
| 1 | 컴파일러 내부 오류 |
| 2 | 입력 오류, 잘못된 사용, 읽을 수 없는 파일 |

## 중간 결과 확인

`tools/show.py`는 Clef 파일의 AST, three-address code, HIR, grammar 파일의 LALR state, table, diagram을 출력합니다.

```sh
uv run tools/show.py ast examples/program-p.clef
uv run tools/show.py hir-opt examples/program-p.clef
uv run tools/show.py table examples/grammars/else.txt
uv run tools/show.py automaton examples/grammars/expr.txt
uv run tools/play.py examples/canon.clef              # LIR을 MIDI로 바꿔 재생
uv run tools/play.py examples/canon.clef -o canon.mid # 재생하지 않고 저장
```

| 첫 번째 인자 | 출력 |
| ------------ | ---- |
| `ast` | AST |
| `tac` | AST에서 만든 three-address code |
| `tac-opt` | algebraic transformation, common subexpression, dead code를 거친 three-address code |
| `hir` | 최적화한 three-address code를 실행한 HIR |
| `hir-opt` | tie와 쉼표를 합친 HIR |
| `states` | state별 item |
| `table` | ACTION/GOTO table |
| `automaton` | diagram과 table을 담은 HTML. 터미널에서 실행하면 브라우저로 바로 열리고, `> lalr.html`처럼 출력을 돌리면 파일로 저장됩니다. 인터넷 연결이 필요합니다. |

| `examples/grammars/` | conflict |
| -------------------- | -------- |
| `expr.txt` | 없음 |
| `ambiguous.txt` | shift/reduce |
| `else.txt` | shift/reduce |
| `reduce.txt` | reduce/reduce |

grammar 파일에는 한 줄에 production을 하나씩 적습니다(`E -> E + T`). 첫 줄의 head가 start symbol입니다.

## 예제

`examples/demo/<phase>/`에 phase마다 `easy.clef`, `medium.clef`, `error.clef`가 있습니다.

```sh
./run.sh --phase ir examples/demo/ir/medium.clef
./run.sh --phase sema examples/demo/sema/error.clef
```

| `examples/` | 내용 |
| ----------- | ---- |
| `program-p.clef` | 짧은 예제 |
| `optimize.clef` | 최적화가 바꾸는 것을 보는 예제. `tac`과 `tac-opt`의 출력을 비교합니다. |
| `canon.clef` | 파헬벨의 카논을 단순화한 것 |
| `pachelbel.clef` | 파헬벨의 카논. 첼로와 바이올린 셋 |

```sh
uv run tools/show.py tac examples/optimize.clef
uv run tools/show.py tac-opt examples/optimize.clef
uv run tools/play.py examples/pachelbel.clef
```

## 개발

```sh
mise run test    # pytest
mise run check   # ruff, pyrefly
mise run dead    # vulture
```

언어와 각 단계의 입출력은 [docs/SPEC.md](docs/SPEC.md)에 있습니다.
