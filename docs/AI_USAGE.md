# AI usage

## Which AI tools you used, and for which phase

Antrophic의 Claude를 사용했습니다.

계획을 세우고 어떤 식을 이 프로젝트를 채워나가야할지 어시스트를 해줬습니다. 테스트 관련은 전부 맡겼습니다. 그리고 렉쳐와 노트를 기반으로 코드화했을 때 어떤 바이브로 코딩을 해야하는지 등등을요. ppt 렉쳐를 실시간으로 보면서 작업하기는 어려우니 시험 공부 겸 정리 노트를 만들어서 했죠.

## One example where the AI was helpful

테스트 파일 작성에 매우 효과적이였습니다. mock data 등을 생성하는 것은 굉장히 번거로운 일이기 때문에... 등등, 또한 보일러 플레이트 코드 생성에도 도움이 됩니다. 제가 cli 생성이나 tools/ 등을 만드는 거는 별로 저에게 유익하지 않기 때문에...

## One example where the AI was wrong, and what you did about it

하드코딩을 너무 좋아하고, 코드 퀄리티가 많이 하락하는 것을 보였습니다. 또한, 주석을 너무 자주 씁니다. 또한 뭐랄까 구조적으로 객체 지향을 잘 활용하지 못하고 일반 함수들을 도배하여 구현하여 구현하는 데 급급한 모습이 보입니다. LALR 구현할 때 많이 느꼈고 계층별로 구분하고 추상화하여 객체 지향을 잘 사용하도록 코드를 다시 짜야했습니다.

## How you tested your compiler (what you wrote by hand, what you generated)

테스트 코드는 직접 작성하지 않고 모두 AI(Claude)가 작성하고 실행했습니다.

| 방법 | 확인하는 것 | 위치 |
| ---- | ----------- | ---- |
| 단위 테스트(pytest) | automata, lexer, LR item과 table, LR driver, parser | `tests/unit/` |
| 설계서 예시 비교 | parse tree와 에러 메시지가 `SPEC.md`와 글자까지 같은지 | `test_parser.py` |
| 무작위 입력(Hypothesis) | 입력에 상관없이 죽지 않는지, 직접 만든 regex engine이 Python `re`와 같은 결과인지 | lexer, scanner, subset, thompson, parser |
| 극단 입력 | 괄호 10,000겹, 수천 줄 | `test_parser.py`, `test_lr_driver.py` |
| 에러 code 예제 | `errors.md`의 code가 실제로 나오는지 | `tests/golden/errors/` |
| 정적 검사 | ruff, pyrefly strict, vulture. commit hook에서 ruff와 pyrefly 실행 | `.githooks/` |

## Two files you can explain line by line. I may pick one of them

뭐 다 상관 없긴 한데 ㅎㅎ. lexer 쪽이 특히 자신 있고...
