from collections.abc import Callable

from clef.grammar.tree import Tree


def format_tree[T](
    roots: list[Tree[T]], label: Callable[[Tree[T]], tuple[str, list[Tree[T]]]]
) -> str:
    """tree들을 가지 모양의 글로. label은 node의 이름과 아래에 펼칠 children

    Example:
        E
        ├─ E
        ├─ +
        └─ T
    """
    lines = list[str]()
    # 깊은 tree에서 RecursionError가 나지 않게 명시적 stack을 쓴다
    # (이 줄의 접두어, 아래 줄에 이어 붙일 접두어, node)
    pending: list[tuple[str, str, Tree[T]]] = [("", "", root) for root in reversed(roots)]

    while pending:
        prefix, indent, tree = pending.pop()
        name, children = label(tree)
        lines.append(prefix + name)

        for position in reversed(range(len(children))):
            last = position == len(children) - 1
            branch = indent + ("└─ " if last else "├─ ")
            below = indent + ("   " if last else "│  ")
            pending.append((branch, below, children[position]))

    return "\n".join(lines)
