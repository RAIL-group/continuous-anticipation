from __future__ import annotations
import collections.abc
import typing
__all__: list[str] = ['Action', 'AndGoal', 'ConcurrentHeuristic', 'ConcurrentHeuristicOptions', 'CondBranch', 'FalseGoal', 'Fluent', 'Goal', 'GoalType', 'GroundedEffect', 'LiteralGoal', 'MCTSPlanner', 'OrGoal', 'ProbBranch', 'State', 'TrueGoal', 'apply_effect_deterministic', 'ff_heuristic', 'get_goal_relevant_action_names', 'get_next_actions', 'get_probabilistic_path_achievers', 'get_relaxed_optimistic_cost', 'get_relaxed_optimistic_costs', 'get_usable_actions', 'seed_planner_rng', 'transition']
class Fluent:
    def __and__(self, arg0: typing.Any) -> ...:
        ...
    def __eq__(self, arg0: Fluent) -> bool:
        ...
    def __getstate__(self) -> tuple[str]:
        ...
    def __hash__(self) -> int:
        ...
    def __init__(self, name: str, *args, negated: bool = False) -> None:
        ...
    def __invert__(self) -> Fluent:
        ...
    def __or__(self, arg0: typing.Any) -> ...:
        ...
    def __rand__(self, arg0: typing.Any) -> ...:
        ...
    def __repr__(self) -> str:
        ...
    def __ror__(self, arg0: typing.Any) -> ...:
        ...
    def __setstate__(self, arg0: tuple) -> None:
        ...
    def evaluate(self, fluents: collections.abc.Set[Fluent]) -> bool:
        """
        Check if this fluent is satisfied by given fluents
        """
    def get_all_literals(self) -> set[Fluent]:
        """
        Get all literal fluents (just this fluent)
        """
    def goal_count(self, fluents: collections.abc.Set[Fluent]) -> int:
        """
        Count how many goal literals are achieved (0 or 1)
        """
    @property
    def args(self) -> list[str]:
        ...
    @property
    def name(self) -> str:
        ...
    @property
    def negated(self) -> bool:
        ...
class GroundedEffect:
    def __eq__(self, arg0: GroundedEffect) -> bool:
        ...
    def __getstate__(self) -> tuple[float, typing.Any, list, list]:
        ...
    def __hash__(self) -> int:
        ...
    def __init__(self, time: typing.SupportsFloat | typing.SupportsIndex, resulting_fluents: collections.abc.Set[Fluent] = set(), prob_effects: collections.abc.Sequence[tuple[typing.SupportsFloat | typing.SupportsIndex, collections.abc.Sequence[GroundedEffect]]] = [], cond_effects: collections.abc.Sequence[tuple[collections.abc.Set[Fluent], collections.abc.Sequence[GroundedEffect]]] = []) -> None:
        ...
    def __repr__(self) -> str:
        ...
    def __setstate__(self, arg0: tuple) -> None:
        ...
    def __str__(self) -> str:
        ...
    @property
    def cond_effects(self) -> list[...]:
        ...
    @property
    def is_conditional(self) -> bool:
        ...
    @property
    def is_probabilistic(self) -> bool:
        ...
    @property
    def prob_effects(self) -> list[...]:
        ...
    @property
    def resulting_fluents(self) -> set[Fluent]:
        ...
    @property
    def time(self) -> float:
        ...
class Action:
    def __eq__(self, arg0: Action) -> bool:
        ...
    def __getstate__(self) -> tuple[typing.Any, typing.Any, typing.Any, typing.Any]:
        ...
    def __hash__(self) -> int:
        ...
    def __init__(self, preconditions: collections.abc.Set[Fluent], effects: collections.abc.Sequence[GroundedEffect], name: str = 'anonymous', extra_cost: typing.SupportsFloat | typing.SupportsIndex = 0.0) -> None:
        ...
    def __repr__(self) -> str:
        ...
    def __setstate__(self, arg0: tuple) -> None:
        ...
    def __str__(self) -> str:
        ...
    @property
    def _neg_precond_flipped(self) -> set[Fluent]:
        ...
    @property
    def _pos_precond(self) -> set[Fluent]:
        ...
    @property
    def effects(self) -> list[GroundedEffect]:
        ...
    @property
    def extra_cost(self) -> float:
        ...
    @property
    def name(self) -> str:
        ...
    @property
    def preconditions(self) -> set[Fluent]:
        ...
class State:
    def __eq__(self, arg0: typing.Any) -> bool:
        ...
    def __getstate__(self) -> tuple[float, typing.Any, list]:
        ...
    def __hash__(self) -> int:
        ...
    def __init__(self, time: typing.SupportsFloat | typing.SupportsIndex = 0.0, fluents: collections.abc.Set[Fluent] = set(), upcoming_effects: collections.abc.Sequence[tuple[typing.SupportsFloat | typing.SupportsIndex, GroundedEffect]] = []) -> None:
        ...
    def __lt__(self, arg0: State) -> bool:
        ...
    def __repr__(self) -> str:
        ...
    def __setstate__(self, arg0: tuple) -> None:
        ...
    def __str__(self) -> str:
        ...
    def copy(self) -> State:
        ...
    def copy_and_zero_out_time(self) -> State:
        ...
    def pop_effect(self) -> None:
        ...
    def queue_effect(self, arg0: GroundedEffect) -> None:
        ...
    def satisfies_precondition(self, action: Action, relax: bool = False) -> bool:
        ...
    def set_time(self, arg0: typing.SupportsFloat | typing.SupportsIndex) -> None:
        ...
    def update_fluents(self, new_fluents: collections.abc.Set[Fluent], relax: bool = False) -> bool:
        ...
    @property
    def fluents(self) -> set[Fluent]:
        ...
    @property
    def time(self) -> float:
        ...
    @time.setter
    def time(self, arg1: typing.SupportsFloat | typing.SupportsIndex) -> None:
        ...
    @property
    def upcoming_effects(self) -> list[tuple[float, GroundedEffect]]:
        ...
class ProbBranch:
    def __getitem__(self, arg0: typing.SupportsInt | typing.SupportsIndex) -> typing.Any:
        ...
    def __init__(self, arg0: typing.SupportsFloat | typing.SupportsIndex, arg1: collections.abc.Sequence[GroundedEffect]) -> None:
        ...
    def __repr__(self) -> str:
        ...
    @property
    def effects(self) -> list[GroundedEffect]:
        ...
    @property
    def prob(self) -> float:
        ...
class CondBranch:
    def __init__(self, arg0: collections.abc.Set[Fluent], arg1: collections.abc.Sequence[GroundedEffect]) -> None:
        ...
    def __repr__(self) -> str:
        ...
    def holds(self, fluents: collections.abc.Set[Fluent]) -> bool:
        """
        Whether the conditions hold in the given fluent set
        """
    @property
    def conditions(self) -> set[Fluent]:
        ...
    @property
    def effects(self) -> list[GroundedEffect]:
        ...
class GoalType:
    """
    Members:
    
      LITERAL
    
      AND
    
      OR
    
      TRUE_GOAL
    
      FALSE_GOAL
    """
    AND: typing.ClassVar[GoalType]
    FALSE_GOAL: typing.ClassVar[GoalType]
    LITERAL: typing.ClassVar[GoalType]
    OR: typing.ClassVar[GoalType]
    TRUE_GOAL: typing.ClassVar[GoalType]
    __members__: typing.ClassVar[dict[str, GoalType]]
    @typing.overload
    def __eq__(self, other: GoalType) -> bool:
        ...
    @typing.overload
    def __eq__(self, other: typing.Any) -> bool:
        ...
    def __getstate__(self) -> int:
        ...
    def __hash__(self) -> int:
        ...
    def __index__(self) -> int:
        ...
    def __init__(self, value: typing.SupportsInt | typing.SupportsIndex) -> None:
        ...
    def __int__(self) -> int:
        ...
    @typing.overload
    def __ne__(self, other: GoalType) -> bool:
        ...
    @typing.overload
    def __ne__(self, other: typing.Any) -> bool:
        ...
    def __repr__(self) -> str:
        ...
    def __setstate__(self, state: typing.SupportsInt | typing.SupportsIndex) -> None:
        ...
    def __str__(self) -> str:
        ...
    @property
    def name(self) -> str:
        ...
    @property
    def value(self) -> int:
        ...
class Goal:
    def __and__(self, arg0: typing.Any) -> Goal:
        ...
    def __eq__(self, arg0: Goal) -> bool:
        ...
    def __hash__(self) -> int:
        ...
    def __or__(self, arg0: typing.Any) -> Goal:
        ...
    def children(self) -> list[Goal]:
        """
        Get children (for AND/OR goals)
        """
    def dnf_branch_count(self) -> int:
        """
        How many branches get_dnf_branches() would build, computed structurally without building any. AND multiplies and OR adds, so this grows exponentially in the number of conjoined disjunctions -- check it before walking the DNF of a machine-generated goal. Saturates rather than overflowing.
        """
    def evaluate(self, fluents: collections.abc.Set[Fluent]) -> bool:
        """
        Check if goal is satisfied by given fluents
        """
    def get_all_literals(self) -> set[Fluent]:
        """
        Get all literal fluents in this goal
        """
    def get_dnf_branches(self) -> list[set[Fluent]]:
        """
        Get DNF branches: list of fluent sets (OR of ANDs)
        """
    def get_type(self) -> GoalType:
        """
        Get the type of this goal
        """
    def goal_count(self, fluents: collections.abc.Set[Fluent]) -> int:
        """
        Count how many goal literals are achieved
        """
    def normalize(self) -> Goal:
        """
        Return normalized form of this goal
        """
class TrueGoal(Goal):
    def __getstate__(self) -> tuple[()]:
        ...
    def __init__(self) -> None:
        ...
    def __repr__(self) -> str:
        ...
    def __setstate__(self, arg0: tuple) -> None:
        ...
class FalseGoal(Goal):
    def __getstate__(self) -> tuple[()]:
        ...
    def __init__(self) -> None:
        ...
    def __repr__(self) -> str:
        ...
    def __setstate__(self, arg0: tuple) -> None:
        ...
class LiteralGoal(Goal):
    def __getstate__(self) -> tuple[Fluent]:
        ...
    def __init__(self, fluent: Fluent) -> None:
        ...
    def __repr__(self) -> str:
        ...
    def __setstate__(self, arg0: tuple) -> None:
        ...
    def fluent(self) -> Fluent:
        """
        Get the fluent for this literal goal
        """
class AndGoal(Goal):
    def __getstate__(self) -> tuple[typing.Any]:
        ...
    def __init__(self, children: collections.abc.Sequence[Goal]) -> None:
        ...
    def __repr__(self) -> str:
        ...
    def __setstate__(self, arg0: tuple) -> None:
        ...
class OrGoal(Goal):
    def __getstate__(self) -> tuple[typing.Any]:
        ...
    def __init__(self, children: collections.abc.Sequence[Goal]) -> None:
        ...
    def __repr__(self) -> str:
        ...
    def __setstate__(self, arg0: tuple) -> None:
        ...
class MCTSPlanner:
    def __call__(self, state: State, goal: Goal, max_iterations: typing.SupportsInt | typing.SupportsIndex = 1000, max_depth: typing.SupportsInt | typing.SupportsIndex = 20, c: typing.SupportsFloat | typing.SupportsIndex = 1.414, heuristic_multiplier: typing.SupportsFloat | typing.SupportsIndex = 1.0) -> str:
        """
        Plan with a Goal object (supports complex AND/OR goals)
        """
    def __init__(self, all_actions: collections.abc.Sequence[Action], lambda_add: typing.SupportsFloat | typing.SupportsIndex = 0.5, lambda_max: typing.SupportsFloat | typing.SupportsIndex = 0.0, lambda_ff: typing.SupportsFloat | typing.SupportsIndex = 0.5, dead_end_penalty: typing.SupportsFloat | typing.SupportsIndex | None = None, heuristic: str = 'concurrent', backup: str = 'max', heuristic_options: ... | None = None) -> None:
        """
        Construct an MCTSPlanner. heuristic='concurrent' (the default) is the concurrency-aware heuristic: lambda_add weights the sum of goal completion times and lambda_ff the makespan. heuristic='ff' mixes the additive (h_add), max (h_max), and relaxed-plan-cost (h_ff) components by the lambda_* weights. backup is 'max' (MaxUCT, the default) or 'mean'.
        
        dead_end_penalty: reward charged for a branch the relaxation proves cannot reach the goal (h = inf), as a flat cost -- the time and extra_cost the branch already spent are not added, so a slow failure is not ranked below a fast one. None (the default) keeps the legacy behavior of clamping h to HEURISTIC_CANNOT_FIND_GOAL_PENALTY, under which dead ends score *better* than reachable states and the search is drawn to them.
        """
    def get_trace_from_last_mcts_tree(self) -> str:
        """
        Get the tree trace from the most recent MCTS planning call
        """
    @property
    def dead_end_penalty(self) -> float | None:
        ...
    @property
    def lambda_add(self) -> float:
        ...
    @property
    def lambda_ff(self) -> float:
        ...
    @property
    def lambda_max(self) -> float:
        ...
class ConcurrentHeuristicOptions:
    """
    Settings of the concurrent heuristic (heuristic_concurrent.hpp). The defaults are the configuration to use; the switches exist for ablations.
    """
    def __init__(self) -> None:
        ...
    @property
    def agent_aware(self) -> bool:
        """
        Schedule goals onto the individual agents; False: one serial agent.
        """
    @agent_aware.setter
    def agent_aware(self, arg0: bool) -> None:
        ...
    @property
    def expected_search(self) -> bool:
        """
        Cost an uncertain search as an expected route over its attempts.
        """
    @expected_search.setter
    def expected_search(self, arg0: bool) -> None:
        ...
    @property
    def joint_found(self) -> bool:
        """
        Plan `at X L` together with the `found X` it implies.
        """
    @joint_found.setter
    def joint_found(self, arg0: bool) -> None:
        ...
    @property
    def lambda_add(self) -> float:
        """
        Weight of the sum of goal completion times (a shaping term).
        """
    @lambda_add.setter
    def lambda_add(self, arg0: typing.SupportsFloat | typing.SupportsIndex) -> None:
        ...
    @property
    def lambda_ms(self) -> float:
        """
        Weight of the makespan.
        """
    @lambda_ms.setter
    def lambda_ms(self, arg0: typing.SupportsFloat | typing.SupportsIndex) -> None:
        ...
    @property
    def route_chaining(self) -> bool:
        """
        Cost an agent's moves as one route; False: relaxed-plan moves.
        """
    @route_chaining.setter
    def route_chaining(self, arg0: bool) -> None:
        ...
    @property
    def timed_init(self) -> bool:
        """
        In-flight effects count when they fire; False: at t = 0.
        """
    @timed_init.setter
    def timed_init(self, arg0: bool) -> None:
        ...
class ConcurrentHeuristic:
    """
    The concurrency-aware heuristic compiled for one action set and goal; call it on states (memoized) or ask for the breakdown of one.
    """
    def __call__(self, state: State) -> float:
        """
        The heuristic value of a state (memoized).
        """
    def __init__(self, actions: collections.abc.Sequence[Action], goal: Goal, options: ConcurrentHeuristicOptions | None = None) -> None:
        ...
    def breakdown(self, state: State) -> dict:
        """
        The value and the schedule behind it: makespan, completion_sum, each goal's finish time and the agent it is assigned to.
        """
def apply_effect_deterministic(fluents: collections.abc.Set[Fluent], effect: GroundedEffect) -> tuple[set[Fluent], list[GroundedEffect]]:
    """
    Apply one effect's deterministic part to a fluent set, sharing the core's implementation: conditional branches are evaluated against the pre-effect fluents, then deletes apply before adds. Returns (new_fluents, triggered_sub_effects); probabilistic branches are left to the caller.
    """
def ff_heuristic(state: State, goal: Goal, all_actions: collections.abc.Sequence[Action], lambda_add: typing.SupportsFloat | typing.SupportsIndex = 0.5, lambda_max: typing.SupportsFloat | typing.SupportsIndex = 0.0, lambda_ff: typing.SupportsFloat | typing.SupportsIndex = 0.5, at_implies_found: bool = True) -> float:
    """
    Compute FF heuristic value for a state with a Goal object. lambda_add/lambda_max/lambda_ff mix the additive (h_add), max (h_max), and relaxed-plan-cost (h_ff) components; defaults are an even split between h_add and h_ff (0.5, 0.0, 0.5). When at_implies_found is true (default), any required `at <entity> <loc>` also requires a reachable `found <entity>`, so search goals need not be spelled out.
    """
def get_goal_relevant_action_names(input_state: State, goal: ..., all_actions: collections.abc.Sequence[Action], at_implies_found: bool = True) -> list[str]:
    """
    Names of all actions that can contribute to the goal under relaxed reachability (the backward closure following every achiever).
    """
def get_next_actions(state: State, all_actions: collections.abc.Sequence[Action]) -> list[Action]:
    """
    Return list of applicable actions for at least one free robot
    """
def get_probabilistic_path_achievers(input_state: State, goal: ..., all_actions: collections.abc.Sequence[Action], at_implies_found: bool = True) -> dict[Fluent, list[tuple[str, float, float, float]]]:
    """
    For each probabilistic fluent on the relaxed path to the goal, return its achievers as (action_name, probability, exec_cost, wait_cost).
    """
def get_relaxed_optimistic_cost(input_state: State, fluent: Fluent, all_actions: collections.abc.Sequence[Action]) -> float:
    """
    Optimistic relaxed-plan cost for a single fluent from the given state
    """
def get_relaxed_optimistic_costs(input_state: State, all_actions: collections.abc.Sequence[Action]) -> dict[Fluent, float]:
    """
    Optimistic relaxed-plan costs for all reachable fluents from the given state
    """
def get_usable_actions(input_state: State, all_actions: collections.abc.Sequence[Action]) -> list[Action]:
    """
    Get actions usable from the given state via forward reachability
    """
def seed_planner_rng(seed: typing.SupportsInt | typing.SupportsIndex) -> None:
    """
    Seed the MCTS outcome-sampling RNG for reproducible planning (thread-local: applies to planner calls from the calling thread)
    """
@typing.overload
def transition(state: State, action: Action = None, relax: bool = False) -> list[tuple[State, float]]:
    ...
@typing.overload
def transition(state: State, action: Action | None = None, relax: bool = False) -> list[tuple[State, float]]:
    ...
