from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import Enum, auto

from clef import ast
from clef.ast import Type
from clef.common.span import Span


class SymbolKind(Enum):
    """이름의 종류

    Example:
        m1 = C4 -> VARIABLE, def f(...) -> FUNCTION, f의 parameter p -> VARIABLE
    """

    VARIABLE = auto()
    FUNCTION = auto()


@dataclass(slots=True)
class Symbol:
    """symbol table의 한 칸. type_은 변수의 타입이나 함수의 반환 타입

    Example:
        def f(p: Phrase): Note = ... -> Symbol(FUNCTION, Type.NOTE, span, (p,))
    """

    kind: SymbolKind
    type_: Type
    span: Span
    parameters: tuple[ast.Parameter, ...] = ()
    used: bool = False


@dataclass(eq=False)
class SymbolTable:
    """scope마다 표를 하나씩 쌓은 stack. 맨 아래가 전역이고 그 위가 함수의 parameter

    Example:
        table.add_entry("m1", symbol), table.lookup("m1") -> symbol
    """

    # 표 하나는 dict(hash table)라서 이름으로 바로 찾음. Clef의 경우 scope가 전역과 함수 둘뿐이라
    # stack 높이는 1 아니면 2
    _scopes: list[dict[str, Symbol]] = field(
        default_factory=lambda: [dict[str, Symbol]()], init=False
    )

    def enter_scope(self) -> None:
        """새 scope를 엶. 함수 본문을 검사하기 직전에 부름"""
        self._scopes.append({})

    def exit_scope(self) -> None:
        """가장 안쪽 scope를 닫음. 그 안의 이름은 밖에서 안 보이게 됨"""
        self._scopes.pop()

    def add_entry(self, name: str, symbol: Symbol) -> bool:
        """가장 안쪽 scope에 등록. 같은 scope에 이미 있으면 등록하지 않고 False

        Example:
            m1을 두 번 등록 -> 두 번째가 False (redeclaration)
        """
        scope = self._scopes[-1]
        if name in scope:
            return False
        scope[name] = symbol
        return True

    def lookup(self, name: str) -> Symbol | None:
        """안쪽 scope부터 찾고 없으면 None

        Example:
            parameter p와 전역 p가 둘 다 있으면 parameter 쪽
        """
        for scope in reversed(self._scopes):
            if name in scope:
                return scope[name]
        return None

    def entries(self) -> Iterator[tuple[str, Symbol]]:
        """보이는 모든 이름. 안쪽 scope가 먼저

        Example:
            did you mean의 후보, 안 쓴 전역 이름(W601) 찾기
        """
        for scope in reversed(self._scopes):
            yield from scope.items()
