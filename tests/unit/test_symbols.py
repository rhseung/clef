from clef.ast import Type
from clef.check.symbols import Symbol, SymbolKind, SymbolTable
from clef.common.span import Span

SPAN = Span(1, 1, 1)


def variable(type_: Type = Type.PHRASE) -> Symbol:
    return Symbol(SymbolKind.VARIABLE, type_, SPAN)


def test_lookup_finds_what_add_entry_stored() -> None:
    table = SymbolTable()
    symbol = variable()
    assert table.add_entry("m1", symbol)
    assert table.lookup("m1") is symbol
    assert table.lookup("m2") is None


def test_add_entry_refuses_a_name_already_in_the_same_scope() -> None:
    table = SymbolTable()
    first = variable(Type.NOTE)
    assert table.add_entry("m1", first)
    assert not table.add_entry("m1", variable(Type.INT))
    assert table.lookup("m1") is first


def test_inner_scope_shadows_the_outer_one_until_it_is_closed() -> None:
    table = SymbolTable()
    outer, inner = variable(Type.PHRASE), variable(Type.INT)
    table.add_entry("p", outer)
    table.enter_scope()
    assert table.add_entry("p", inner)
    assert table.lookup("p") is inner
    table.exit_scope()
    assert table.lookup("p") is outer


def test_outer_names_are_visible_from_the_inner_scope() -> None:
    table = SymbolTable()
    symbol = variable()
    table.add_entry("m1", symbol)
    table.enter_scope()
    assert table.lookup("m1") is symbol


def test_names_of_a_closed_scope_are_gone() -> None:
    table = SymbolTable()
    table.enter_scope()
    table.add_entry("p", variable())
    table.exit_scope()
    assert table.lookup("p") is None


def test_entries_lists_the_inner_scope_first() -> None:
    table = SymbolTable()
    table.add_entry("m1", variable())
    table.add_entry("m2", variable())
    table.enter_scope()
    table.add_entry("p", variable())
    assert [name for name, _ in table.entries()] == ["p", "m1", "m2"]
