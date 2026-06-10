"""Approved join-path selection."""

from collections import defaultdict, deque

from northwind_agent.ontology.models import JoinMapping


class JoinPathError(ValueError):
    """Raised when approved tables cannot be connected."""


def select_join_path(
    root_table: str,
    required_tables: set[str],
    joins: dict[str, JoinMapping],
) -> list[JoinMapping]:
    """Select deterministic shortest approved paths from a root table."""

    adjacency: dict[str, list[tuple[str, JoinMapping]]] = defaultdict(list)
    for join in joins.values():
        adjacency[join.left_table].append((join.right_table, join))
        adjacency[join.right_table].append((join.left_table, join))
    for neighbors in adjacency.values():
        neighbors.sort(key=lambda item: item[1].id)

    selected: dict[str, JoinMapping] = {}
    connected = {root_table}
    for target in sorted(required_tables - connected):
        queue: deque[tuple[str, list[JoinMapping]]] = deque([(root_table, [])])
        visited = {root_table}
        path: list[JoinMapping] | None = None
        while queue:
            table, current_path = queue.popleft()
            if table == target:
                path = current_path
                break
            for neighbor, join in adjacency[table]:
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, [*current_path, join]))
        if path is None:
            raise JoinPathError(
                f"No approved join path from {root_table} to {target}"
            )
        for join in path:
            selected[join.id] = join
            connected.update((join.left_table, join.right_table))
    return list(selected.values())
