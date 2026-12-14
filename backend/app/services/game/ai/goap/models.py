"""GOAP Bot data models and world state representation."""
from dataclasses import dataclass, field
from enum import Enum

class BotArchetype(str, Enum):
    DEMOGRAPHIC_WELFARE = "DEMOGRAPHIC_WELFARE"     # Population growth, high disposable income, 4% taxes
    ECONOMIC_EXPORTER = "ECONOMIC_EXPORTER"         # Export dominance, price dumping, 20% tariffs on enemies
    MILITARIST_CONQUEROR = "MILITARIST_CONQUEROR"   # Early neutral conquest, proactive war declaration, elite troops
    SHADOW_INTELLIGENCE = "SHADOW_INTELLIGENCE"     # Espionage infiltration, tax/price disruption, army sabotage


@dataclass
class WorldState:
    """Feature vector of bot world state oriented towards Total Score."""
    has_overpopulation_risk: bool = False
    has_neutral_neighbor: bool = False
    has_border_threat: bool = False
    is_at_war: bool = False
    army_superiority: bool = False
    rival_infiltrated: bool = False
    rival_sabotaged_weaken: bool = False
    rival_sabotaged_taxes: bool = False
    export_advantage: bool = False
    high_disposable_income: bool = False
    budget_tier: int = 0  # 0: <40k, 1: 40k-100k, 2: >100k
    budget: int = 0
    researched_techs: set[tuple[str, str]] = field(default_factory=set)
    provinces_count: int = 1
    frontline_count: int = 0
    enemies_count: int = 0
    neutral_neighbors_count: int = 0
    # Total Score features (Meta-Goal: Winning the Game)
    bot_total_score: int = 0
    leader_total_score: int = 0
    score_gap: int = 0  # bot_total_score - leader_total_score (negative = behind the leader)
    is_score_leader: bool = False
    current_round: int = 1
    rounds_remaining: int = 29
    # Strategic axis features [0 - Extreme Aggression, 100 - Resource Collection / Pacifism]
    axis_position: float = 50.0
    base_anomaly: float = 0.0
    resource_shift: float = 0.0
    # Capital defense and survival
    has_lost_capital: bool = False
    lost_capital_id: str | None = None
    capital_threatened: bool = False
    capital_depopulation_risk: bool = False
    # Conquest of weaker neighbors (resource advantage)
    has_vulnerable_neighbor: bool = False
    vulnerable_neighbor_id: str | None = None
    # Military campaign lock (army consumed in battle)
    is_campaign_active: bool = False
    campaign_target: str | None = None
    # Espionage awareness: infiltration capability
    can_infiltrate_rival: bool = True

    def copy(self) -> "WorldState":
        return WorldState(
            has_overpopulation_risk=self.has_overpopulation_risk,
            has_neutral_neighbor=self.has_neutral_neighbor,
            has_border_threat=self.has_border_threat,
            is_at_war=self.is_at_war,
            army_superiority=self.army_superiority,
            rival_infiltrated=self.rival_infiltrated,
            rival_sabotaged_weaken=self.rival_sabotaged_weaken,
            rival_sabotaged_taxes=self.rival_sabotaged_taxes,
            export_advantage=self.export_advantage,
            high_disposable_income=self.high_disposable_income,
            budget_tier=self.budget_tier,
            budget=self.budget,
            researched_techs=set(self.researched_techs),
            provinces_count=self.provinces_count,
            frontline_count=self.frontline_count,
            enemies_count=self.enemies_count,
            neutral_neighbors_count=self.neutral_neighbors_count,
            bot_total_score=self.bot_total_score,
            leader_total_score=self.leader_total_score,
            score_gap=self.score_gap,
            is_score_leader=self.is_score_leader,
            current_round=self.current_round,
            rounds_remaining=self.rounds_remaining,
            axis_position=self.axis_position,
            base_anomaly=self.base_anomaly,
            resource_shift=self.resource_shift,
            has_lost_capital=self.has_lost_capital,
            lost_capital_id=self.lost_capital_id,
            capital_threatened=self.capital_threatened,
            capital_depopulation_risk=self.capital_depopulation_risk,
            has_vulnerable_neighbor=self.has_vulnerable_neighbor,
            vulnerable_neighbor_id=self.vulnerable_neighbor_id,
            is_campaign_active=self.is_campaign_active,
            campaign_target=self.campaign_target,
            can_infiltrate_rival=self.can_infiltrate_rival,
        )

    def to_hashable_key(self) -> tuple:
        return (
            self.has_overpopulation_risk,
            self.has_neutral_neighbor,
            self.has_border_threat,
            self.is_at_war,
            self.army_superiority,
            self.rival_infiltrated,
            self.rival_sabotaged_weaken,
            self.rival_sabotaged_taxes,
            self.export_advantage,
            self.high_disposable_income,
            self.budget_tier,
            len(self.researched_techs),
            self.provinces_count,
            self.frontline_count // 20,
            self.is_score_leader,
            self.score_gap // 5000,
            int(self.axis_position // 10),
            self.has_lost_capital,
            self.capital_threatened,
            self.capital_depopulation_risk,
            self.has_vulnerable_neighbor,
            self.is_campaign_active,
            self.can_infiltrate_rival,
        )

