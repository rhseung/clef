# Clef

도구 버전은 `mise.toml`, Python 패키지 버전은 `pyproject.toml`과 `uv.lock`에 고정한다. 전역 설치에 기대지 않는다. 의존성은 `mise exec -- uv add <이름>==<버전>`으로만 바꾼다.

```sh
mise install       # Python 3.14와 uv
mise run setup     # 가상 환경과 커밋 훅. 처음 한 번
mise run test
mise run check     # ruff, pyrefly
mise run dead      # vulture
./run.sh --phase lex examples/canon.clef
uv run tools/show.py table examples/grammars/else.txt   # 시연용
uv run tools/play.py examples/canon.clef                # 시연용. MIDI로 재생
```

언어와 각 단계의 입출력은 `docs/SPEC.md`가 정한다.

## 테스트 분담

`src/`는 사람이 직접 작성하고, 테스트(`tests/`)의 작성과 실행은 에이전트가 맡는다. 에이전트는 테스트가 실패해도 `src/`를 고치지 않고 원인을 알린다. 이 분담은 `docs/AI_USAGE.md`의 테스트 방법에 그대로 적는다.

## docstring

클래스, 함수, 메소드에 한 줄 docstring을 단다. 아주 단순하게 적고, 직접 쓴 주석처럼 짧게 끝낸다. `Args:`, `Returns:`는 쓰지 않는다.

예시는 설명보다 중요하므로 뻔한 곳이 아니면 넣는다. 실행되는 예시는 `>>>`로 쓰고(`import`나 준비 줄 없이 되는 곳), 그 밖은 `Example:` 아래에 `"C10" -> E002`처럼 적는다. `pytest`는 `--doctest-modules`로 `>>>`만 검사한다.

전문 용어는 번역하지 않고 교재의 영어 그대로 쓴다(`item`, `dot`, `nonterminal`, `production rule`, `canonical collection`, `state`, `transition`). "정규 모음", "생산"처럼 옮겨 적지 않는다.
