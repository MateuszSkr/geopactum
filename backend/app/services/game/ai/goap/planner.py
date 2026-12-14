"""A* GOAP state-space planner."""
import heapq
import logging
from typing import Protocol

from .models import WorldState

logger = logging.getLogger(__name__)


class GOAPAction(Protocol):
    """Protocol for atomic GOAP state-space actions."""

    name: str
    cost: float

    def is_valid(self, state: WorldState) -> bool: ...
    def apply(self, state: WorldState) -> WorldState: ...


class GOAPGoal(Protocol):
    """Protocol for GOAP target goals with admissibility heuristic."""

    name: str

    def is_satisfied(self, state: WorldState) -> bool: ...
    def heuristic_distance(self, state: WorldState) -> float: ...

class AStarGOAPPlanner:
    """
    A* planner operating over WorldState space and atomic GOAP actions:
    f(s) = g(s) + h(s)
    - g(s): cumulative cost of actions from action database
    - h(s): heuristic distance to goal fulfillment
    """

    def __init__(self, available_actions: list[GOAPAction]):
        self.available_actions = available_actions

    def plan(self, initial_state: WorldState, goal: GOAPGoal, max_iterations: int = 300) -> list[GOAPAction]:
        if goal.is_satisfied(initial_state):
            return []

        # Priority queue stores: (f_score, counter, current_state, action_path)
        counter = 0
        h_start = goal.heuristic_distance(initial_state)
        open_set: list[tuple[float, int, WorldState, list[GOAPAction]]] = []
        heapq.heappush(open_set, (h_start, counter, initial_state, []))

        g_scores: dict[tuple, float] = {initial_state.to_hashable_key(): 0.0}
        closed_set: set[tuple] = set()

        best_partial_path: list[GOAPAction] = []
        best_partial_h: float = h_start

        iterations = 0
        while open_set and iterations < max_iterations:
            iterations += 1
            _f, _, current_state, path = heapq.heappop(open_set)

            if goal.is_satisfied(current_state):
                logger.debug(f"[GOAPPlanner] Found optimal plan ({len(path)} actions) for {goal.name}")
                return path

            state_key = current_state.to_hashable_key()
            if state_key in closed_set:
                continue
            closed_set.add(state_key)

            current_g = g_scores.get(state_key, float("inf"))

            for action in self.available_actions:
                if not action.is_valid(current_state):
                    continue

                next_state = action.apply(current_state)
                next_key = next_state.to_hashable_key()

                if next_key in closed_set:
                    continue

                tentative_g = current_g + action.cost
                if tentative_g < g_scores.get(next_key, float("inf")):
                    g_scores[next_key] = tentative_g
                    h = goal.heuristic_distance(next_state)
                    if h < best_partial_h:
                        best_partial_h = h
                        best_partial_path = path + [action]

                    f_next = tentative_g + h
                    counter += 1
                    heapq.heappush(open_set, (f_next, counter, next_state, path + [action]))

        logger.debug(f"[GOAPPlanner] Returning best partial plan ({len(best_partial_path)} actions)")
        return best_partial_path

