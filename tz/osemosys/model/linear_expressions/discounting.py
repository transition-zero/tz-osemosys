from typing import Dict

import xarray as xr
from linopy import LinearExpression, Model


def discounting_factors(
    discount_rate: xr.DataArray, cost_of_capital: xr.DataArray, operating_life: xr.DataArray
) -> tuple[xr.DataArray, xr.DataArray]:
    """Return the present value of an annuity and the capital recovery factor.

    At zero interest, n annual unit payments are worth n and recovering one unit
    of capital over n years costs 1/n per year. The two rates can be zero independently.
    """
    social_rate = discount_rate.where(discount_rate != 0)
    financing_rate = cost_of_capital.where(cost_of_capital != 0)

    annuity = (1 - (1 + social_rate) ** -operating_life) * (1 + social_rate) / social_rate
    recovery = (1 - (1 + financing_rate) ** -1) / (1 - (1 + financing_rate) ** -operating_life)

    return (
        annuity.where(discount_rate != 0, operating_life),
        recovery.where(cost_of_capital != 0, 1 / operating_life),
    )


def add_lex_discounting(ds: xr.Dataset, m: Model, lex: Dict[str, LinearExpression]):

    # discounting
    DiscountFactor = (1 + ds["DiscountRate"]) ** (ds.coords["YEAR"] - min(ds.coords["YEAR"]))

    DiscountFactorMid = (1 + ds["DiscountRate"]) ** (
        ds.coords["YEAR"] - min(ds.coords["YEAR"]) + 0.5
    )

    DiscountFactorSalvage = (1 + ds["DiscountRate"]) ** (
        1 + max(ds.coords["YEAR"]) - min(ds.coords["YEAR"])
    )

    PVAnnuity, CapitalRecoveryFactor = discounting_factors(
        ds["DiscountRate"], ds["DiscountRateIdv"], ds["OperationalLife"]
    )

    # salvage value
    # SV1/SV2 fractions use DiscountRate (social) so the salvage fraction is consistent
    # with PVAnnuity(DiscountRate) used in CapitalInvestment. When DiscountRateIdv != DiscountRate,
    # using the social rate ensures the remaining-value fraction reflects the same discount
    # basis as the full capital cost, avoiding end-of-horizon distortions.
    SV1Numerator = (1 + ds["DiscountRate"]) ** (max(ds.coords["YEAR"]) - ds.coords["YEAR"] + 1) - 1

    SV1Denominator = (1 + ds["DiscountRate"]) ** ds["OperationalLife"] - 1

    SV2Numerator = max(ds.coords["YEAR"]) - ds.coords["YEAR"] + 1

    SV2Denominator = ds["OperationalLife"]

    sv1_mask = (
        (ds["DepreciationMethod"] == 1)
        & ((ds.coords["YEAR"] + ds["OperationalLife"] - 1) > max(ds.coords["YEAR"]))
        & (ds["DiscountRate"] > 0)
    )
    sv2_mask = (
        (ds["DepreciationMethod"] == 1)
        & ((ds.coords["YEAR"] + ds["OperationalLife"] - 1) > max(ds.coords["YEAR"]))
        & (ds["DiscountRate"] == 0)
    ) | (
        (ds["DepreciationMethod"] == 2)
        & ((ds.coords["YEAR"] + ds["OperationalLife"] - 1) > max(ds.coords["YEAR"]))
    )

    lex.update(
        {
            "DiscountFactor": DiscountFactor,
            "DiscountFactorMid": DiscountFactorMid,
            "DiscountFactorSalvage": DiscountFactorSalvage,
            "PVAnnuity": PVAnnuity,
            "CapitalRecoveryFactor": CapitalRecoveryFactor,
            "SV1Numerator": SV1Numerator,
            "SV1Denominator": SV1Denominator,
            "SV2Numerator": SV2Numerator,
            "SV2Denominator": SV2Denominator,
            "sv1_mask": sv1_mask,
            "sv2_mask": sv2_mask,
        }
    )
