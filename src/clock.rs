//! Pure time arithmetic. Absolute timestamps come exclusively from Valkey TIME.
use serde::{Deserialize, Serialize};

#[derive(Debug, Serialize, Deserialize, Clone, Copy, PartialEq)]
#[serde(rename_all = "snake_case")]
pub enum Mode {
    Unlimited,
    SuddenDeath,
    Fischer,
    Bronstein,
    SimpleDelay,
    Byoyomi,
    Multistage,
    Correspondence,
}
#[derive(Debug, Serialize, Deserialize, Clone)]
#[serde(deny_unknown_fields)]
pub struct Stage {
    pub moves: Option<u64>,
    pub initial_ms: u64,
    #[serde(default)]
    pub increment_ms: u64,
}
#[derive(Default, Debug, Serialize, Deserialize, Clone)]
#[serde(deny_unknown_fields)]
pub struct Config {
    #[serde(default)]
    pub initial_ms: u64,
    #[serde(default)]
    pub increment_ms: u64,
    #[serde(default)]
    pub delay_ms: u64,
    #[serde(default)]
    pub periods: u64,
    #[serde(default)]
    pub period_ms: u64,
    #[serde(default)]
    pub days_per_move: u64,
    #[serde(default)]
    pub stages: Vec<Stage>,
}
#[derive(Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Control {
    #[serde(rename = "type")]
    pub kind: Mode,
    #[serde(default)]
    pub white_config: Config,
    pub black_config: Option<Config>,
}
#[derive(Debug, Serialize, Deserialize, Clone)]
pub struct Clock {
    pub white_ms: u64,
    pub black_ms: u64,
    pub last_move_at: u64,
    pub running_for: Option<String>,
    pub active_delay_remaining_ms: u64,
    pub white_stage: usize,
    pub black_stage: usize,
    pub white_byoyomi_periods: u64,
    pub black_byoyomi_periods: u64,
}
const DAY: u64 = 86_400_000;
impl Config {
    fn valid(&self, m: Mode) -> bool {
        use Mode::*;
        let c = self;
        if c.initial_ms > 7 * DAY
            || c.increment_ms > DAY
            || c.delay_ms > DAY
            || c.periods > 100
            || c.period_ms > DAY
            || c.days_per_move > 365
        {
            return false;
        }
        if (m != Fischer && c.increment_ms != 0)
            || (!matches!(m, Bronstein | SimpleDelay) && c.delay_ms != 0)
            || (m != Byoyomi && (c.periods != 0 || c.period_ms != 0))
            || (m != Multistage && !c.stages.is_empty())
            || (m != Correspondence && c.days_per_move != 0)
        {
            return false;
        }
        match m {
            Unlimited => c.initial_ms == 0,
            Correspondence => c.days_per_move > 0 && c.initial_ms == 0,
            Byoyomi => c.periods > 0 && c.period_ms > 0,
            Multistage => {
                c.initial_ms == 0
                    && (2..=10).contains(&c.stages.len())
                    && c.stages.iter().enumerate().all(|(i, s)| {
                        s.initial_ms <= 7 * DAY
                            && s.initial_ms > 0
                            && s.increment_ms <= DAY
                            && if i + 1 == c.stages.len() {
                                s.moves.is_none()
                            } else {
                                matches!(s.moves, Some(1..=512))
                            }
                    })
            }
            _ => c.initial_ms > 0,
        }
    }
    fn base(&self) -> u64 {
        self.stages
            .first()
            .map_or(self.initial_ms + self.days_per_move * DAY, |s| s.initial_ms)
    }
}
impl Control {
    fn config(&self, white: bool) -> &Config {
        if white {
            &self.white_config
        } else {
            self.black_config.as_ref().unwrap_or(&self.white_config)
        }
    }
    fn delay(&self, white: bool) -> u64 {
        if self.kind == Mode::SimpleDelay {
            self.config(white).delay_ms
        } else {
            0
        }
    }
    pub fn start(&self, turn: &str, now: u64) -> Result<Option<Clock>, &'static str> {
        let w = self.config(true);
        let b = self.config(false);
        if !matches!(turn, "w" | "b") || !w.valid(self.kind) || !b.valid(self.kind) {
            return Err("INVALID_TIME_CONTROL");
        }
        if self.kind == Mode::Unlimited {
            return Ok(None);
        }
        Ok(Some(Clock {
            white_ms: w.base(),
            black_ms: b.base(),
            last_move_at: now,
            running_for: Some(turn.to_owned()),
            active_delay_remaining_ms: self.delay(turn == "w"),
            white_stage: 0,
            black_stage: 0,
            white_byoyomi_periods: w.periods,
            black_byoyomi_periods: b.periods,
        }))
    }
    pub fn deadline(&self, t: &Clock) -> Option<u64> {
        let white = t.running_for.as_deref()? == "w";
        let (left, periods) = if white {
            (t.white_ms, t.white_byoyomi_periods)
        } else {
            (t.black_ms, t.black_byoyomi_periods)
        };
        Some(t.last_move_at + left + self.delay(white) + periods * self.config(white).period_ms)
    }
    // The clock stores turn-start balances. A stopped clock gets no bonus.
    pub fn settle(&self, t: &mut Clock, now: u64, played: u64, commit: bool) -> bool {
        let Some(end) = self.deadline(t) else {
            return false;
        };
        let white = t.running_for.as_deref() == Some("w");
        let c = self.config(white);
        let elapsed = now.saturating_sub(t.last_move_at);
        let (left, periods, stage) = if white {
            (
                &mut t.white_ms,
                &mut t.white_byoyomi_periods,
                &mut t.white_stage,
            )
        } else {
            (
                &mut t.black_ms,
                &mut t.black_byoyomi_periods,
                &mut t.black_stage,
            )
        };
        let overtime = elapsed.saturating_sub(*left);
        *left = left.saturating_sub(elapsed.saturating_sub(self.delay(white)));
        if self.kind == Mode::Byoyomi {
            *periods = periods.saturating_sub(overtime / c.period_ms);
        }
        t.last_move_at = now;
        if now >= end || !commit {
            t.running_for = None;
            t.active_delay_remaining_ms = 0;
            return now >= end;
        }
        match self.kind {
            Mode::Fischer => *left += c.increment_ms,
            Mode::Bronstein => *left += elapsed.min(c.delay_ms),
            Mode::Multistage => {
                *left += c.stages[*stage].increment_ms;
                let boundary: u64 = c.stages[..=*stage].iter().filter_map(|s| s.moves).sum();
                if c.stages[*stage].moves.is_some() && played == boundary {
                    *stage += 1;
                    *left += c.stages[*stage].initial_ms
                }
            }
            Mode::Correspondence => *left = c.base(),
            _ => {}
        }
        t.running_for = Some(if white { "b" } else { "w" }.into());
        t.active_delay_remaining_ms = self.delay(!white);
        false
    }
}

impl Control {
    /// Articles 9.5.3 and A.3. The service classifies conventional timed
    /// games by the initial allotment plus sixty increments per side.
    pub fn claim_penalty_ms(&self, white: bool) -> u64 {
        let c = self.config(white);
        match self.kind {
            Mode::Unlimited => 0,
            Mode::Fischer | Mode::SuddenDeath | Mode::Bronstein | Mode::SimpleDelay
                if c.initial_ms + 60 * c.increment_ms < 3_600_000 =>
            {
                60_000
            }
            _ => 120_000,
        }
    }
}
