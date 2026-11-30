"""SPEC 2단계 형식의 parse tree"""

from clef.format.tree import format_tree
from clef.grammar.lr_driver import ERROR
from clef.grammar.tree import ErrorNode, Leaf, Node, Tree
from clef.lexer.token import Eq, KwDef, KwKey, KwTempo, KwTime, KwTrack, KwUnit, Token
from clef.parser.rules import NT

# 하나뿐인 child도 이어 쓰지 않고 항상 아래에 펼치는 nonterminal
BLOCKS = frozenset({NT.Parallel, NT.Sequence})

# header와 statement는 첫 keyword로 SPEC의 이름이 정해지고, 없으면 AssignStatement
STATEMENT_NAMES: dict[type[Token], str] = {
    KwTime: "TimeHeader",
    KwKey: "KeyHeader",
    KwTempo: "TempoHeader",
    KwUnit: "UnitHeader",
    KwTrack: "TrackStatement",
    KwDef: "DefinitionStatement",
}


def _leaf_name(token: Token) -> str:
    """글자가 정해진 terminal은 글자만, 아니면 kind와 lexeme

    Example:
        "+", "IDENT m1"
    """
    return token.spelling or f"{token.kind} {token.lexeme}"


def _skip_expression(tree: Tree[Token]) -> Tree[Token]:
    """Expression node는 건너뜀"""
    while isinstance(tree, Node) and tree.head == NT.Expression:
        tree = tree.children[0]
    return tree


def _statement(node: Node[Token]) -> tuple[str, list[Tree[Token]]]:
    """header나 statement의 이름과 children. keyword와 =는 이름에 드러나므로 뺌

    Example:
        track piano = m1 -> "TrackStatement", [IDENT piano, Parallel]
    """
    first = node.children[0]
    assert isinstance(first, Leaf)
    name = STATEMENT_NAMES.get(type(first.token))
    children = node.children if name is None else node.children[1:]
    kept = [
        _skip_expression(child)
        for child in children
        if not (isinstance(child, Leaf) and isinstance(child.token, Eq))
    ]
    return name or "AssignStatement", kept


def _chain(node: Node[Token]) -> tuple[str, list[Tree[Token]]]:
    """child가 하나인 동안 이름을 이어 씀

    Example:
        "Item -> Postfix -> Atom -> IDENT m1"
    """
    names = [node.head]
    children = [_skip_expression(child) for child in node.children]

    while names[-1] not in BLOCKS and len(children) == 1:
        match children[0]:
            case Leaf(token=token):
                names.append(_leaf_name(token))
                children = list[Tree[Token]]()
            case Node(head=head) as child if head not in BLOCKS:
                names.append(head)
                children = [_skip_expression(c) for c in child.children]
            case _:
                break

    return " -> ".join(names), children


def _label(tree: Tree[Token]) -> tuple[str, list[Tree[Token]]]:
    """node의 이름과 아래에 펼칠 children"""
    match tree:
        case Leaf(token=token):
            return _leaf_name(token), []
        case ErrorNode():
            return ERROR, []
        case Node(head=NT.Statement | NT.Header):
            return _statement(tree)
        case Node():
            return _chain(tree)


def format_parse_tree(program: Tree[Token]) -> str:
    """header와 statement마다 tree 하나

    Example:
        TrackStatement
        ├─ IDENT piano
        └─ Parallel
    """
    assert isinstance(program, Node)
    lines = program.children[0]
    assert isinstance(lines, Node)
    roots = [
        line.children[0]
        for line in lines.children
        if isinstance(line, Node) and line.head == NT.Line
    ]
    return format_tree(roots, _label)
