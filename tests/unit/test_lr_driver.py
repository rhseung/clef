from collections.abc import Collection

from clef.format.tree import format_tree
from clef.grammar.grammar import END, Grammar, Production, augmented_grammar
from clef.grammar.lalr import LALR
from clef.grammar.lr_driver import parse
from clef.grammar.tree import ErrorNode, Leaf, Node, Tree, TreeSemantics


def make(*rules: str) -> Grammar:
    pairs = [rule.split("->") for rule in rules]
    productions = tuple(Production(head.strip(), tuple(body.split())) for head, body in pairs)
    return augmented_grammar(productions[0].head, productions)


def run(
    grammar: Grammar, text: str, flatten: frozenset[str] = frozenset()
) -> tuple[Tree[str] | None, list[int]]:
    tokens = text.split()
    errors: list[int] = []

    def report(index: int, _: Collection[str]) -> None:
        errors.append(index)
        assert len(errors) < 20, "error recovery does not advance"

    table = LALR.of(grammar).table
    assert not table.conflicts
    semantics = TreeSemantics[str](flatten)
    tree = parse(grammar, table, tokens, [*tokens, END], semantics, ";", report)
    return tree, errors


def label(tree: Tree[str]) -> tuple[str, list[Tree[str]]]:
    match tree:
        case Leaf(token=token):
            return token, []
        case Node(head=head, children=children):
            return head, children
        case ErrorNode():
            return "ERROR", []


def show(tree: Tree[str] | None) -> str:
    assert tree is not None
    return format_tree([tree], label)


EXPR = make("E -> E + T", "E -> T", "T -> ( E )", "T -> id")
LINES = make("S -> L", "L -> L St", "L -> St", "St -> a ;", "St -> ERROR ;")


def test_builds_the_parse_tree() -> None:
    tree, errors = run(EXPR, "id + id")
    assert errors == []
    assert show(tree) == "E\n├─ E\n│  └─ T\n│     └─ id\n├─ +\n└─ T\n   └─ id"


def test_accepts_nested_input_and_rejects_bad_input() -> None:
    assert run(EXPR, "( id + ( id ) ) + id")[0] is not None
    for text in ["", "id +", "+ id", "( id", "id id"]:
        tree, errors = run(EXPR, text)
        assert tree is None, text
        assert len(errors) == 1, text


def test_epsilon_production_makes_a_node_without_children() -> None:
    grammar = make("S -> A b", "A -> a", "A ->")
    tree, errors = run(grammar, "b")
    assert errors == []
    assert isinstance(tree, Node)
    empty = tree.children[0]
    assert isinstance(empty, Node)
    assert (empty.head, empty.children) == ("A", [])
    assert run(grammar, "a b")[0] is not None


def test_flatten_keeps_a_left_recursive_list_flat() -> None:
    tree, _ = run(LINES, "a ; a ; a ;", frozenset({"L"}))
    assert isinstance(tree, Node)
    items = tree.children[0]
    assert isinstance(items, Node)
    assert [child.head for child in items.children if isinstance(child, Node)] == ["St"] * 3


def test_deep_tree_formats_without_recursion_error() -> None:
    tree, _ = run(LINES, "a ; " * 3000)
    assert show(tree).count("St") == 3000


def test_recovers_at_the_start_of_a_statement() -> None:
    tree, errors = run(LINES, "a ; b ; a ;", frozenset({"L"}))
    assert errors == [2]
    assert show(tree).count("ERROR") == 1
    # 틀린 token이 lookahead면 앞의 "a ;"는 reduce되기 전에 pop된다. tree는 2문장이다.
    assert show(tree).count("St") == 2


def test_recovers_in_the_middle_of_a_statement() -> None:
    tree, errors = run(LINES, "a ; a a ; a ;", frozenset({"L"}))
    assert errors == [3]
    assert show(tree).count("ERROR") == 1


def test_reports_every_bad_statement() -> None:
    _, errors = run(LINES, "b ; a ; c ; a ;")
    assert errors == [0, 4]


def test_gives_up_when_there_is_nothing_to_sync_on() -> None:
    tree, errors = run(LINES, "a ; b b")
    assert tree is None
    assert errors == [2]
