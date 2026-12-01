"""The medium risk profile as the spec gives it (appendix 1, section 5), for tests whose figures are
the spec's own and for the recorded answers, which were saved under it. The profile the sims use is
`config/risk_profile.toml`, changed on 2026-12-01 (`docs/build-up-settings.md`)."""

from jev_trader.risk import RiskProfile

SPEC_RISK = RiskProfile(
    name="medium",
    trade_risk_limit=0.01,
    size_buckets=(0.2, 0.4, 0.8, 1.2, 2.0),
    position_limit=2.0,
    exposure_limit=2.0,
    daily_loss_limit=0.05,
    forced_close_share=0.25,
    no_new_stock_trade_bars=2,
    screen_cut_off=0.5,
)
