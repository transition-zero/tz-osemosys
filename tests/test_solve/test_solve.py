from pathlib import Path

import numpy as np
import pytest
import xarray as xr

from tz.osemosys import Model

EXAMPLE_YAML = "examples/utopia/main.yaml"


def test_model_construction_from_yaml():
    """
    Check Runspec can be converted to dataset
    """

    model = Model.from_yaml(EXAMPLE_YAML)

    model._build()

    model._m.solve(solver_name="highs")

    assert model._m.termination_condition == "optimal"
    assert np.round(model._m.objective.value) == 29039.0


def test_model_solve_from_otoole_csv():
    """
    Check that a model can be constructed and solved from a otoole style set of CSVs
    """

    path = "examples/otoole_compat/input_csv/otoole-simple-hydro"

    model = Model.from_otoole_csv(path)
    model.solve(solver_name="highs")

    assert model._m.termination_condition == "optimal"
    assert np.round(model._m.objective.value) == 5591653.0


def test_model_save_netcdf(tmp_path: Path):
    model = Model.from_yaml(EXAMPLE_YAML)
    assert not hasattr(model, "_data")
    model.save_netcdf(tmp_path / "model.build.nc")
    assert hasattr(model, "_data")
    model.solve(solver_name="highs")
    assert model._solution is not None
    model.save_netcdf(tmp_path / "model.solve.nc")

    ds = xr.load_dataset(tmp_path / "model.solve.nc")
    for var in model._data:
        xr.testing.assert_identical(ds[var], model._data[var])
    for var in model._solution:
        xr.testing.assert_identical(ds[var], model._solution[var])


def test_most_simple():
    model = Model(
        id="test-feasibility",
        time_definition=dict(id="years-only", years=range(2020, 2031)),
        regions=[dict(id="single-region")],
        commodities=[dict(id="electricity", demand_annual=25)],
        impacts=[],
        technologies=[
            dict(
                id="coal-gen",
                operating_life=2,
                capex=400,
                operating_modes=[
                    dict(
                        id="generation",
                        opex_variable=5,
                        output_activity_ratio={"electricity": 1},
                    )
                ],
            )
        ],
    )

    model._build()

    model._m.solve(solver_name="highs")

    assert model._m.termination_condition == "optimal"
    assert np.round(model._m.objective.value) == 45736.0


def test_simple_trade():
    """
    2 region model, both regions have electricity demand and are able to trade with each other, but
    generating capacity can be constructed with 0 capex in the first region (R1), and non-zero cost
    in the second region (R2).

    Trade capacity additions are limited so that R2 imports as much energy as it can from R1, and
    then installs its own generating capacity to make up any shortfall.

    A maximum availability_factor of 80% is set, so installed trade capacity can only be used for
    80% of the time.

    Pseudo units and a capacity_activity_unit_ratio of 2 is used.
    """
    model = Model(
        id="test-trade",
        time_definition=dict(id="years-only", years=range(2020, 2031)),
        regions=[dict(id="R1"), dict(id="R2")],
        trade=[
            dict(
                id="electricity transmission",
                commodity="electricity",
                trade_routes={"R1": {"R2": {"*": True}}},
                capex={"R1": {"R2": {"*": 100}}},
                operating_life={"R1": {"R2": {"*": 2}}},
                trade_loss={"*": {"*": {"*": 0.1}}},
                residual_capacity={"R1": {"R2": {"*": 5}}},
                capacity_additional_max={"R1": {"R2": {"*": 5}}},
                cost_of_capital={"R1": {"R2": 0.1}},
                construct_region_pairs=True,
                capacity_activity_unit_ratio=2,
                # the R2:R1 constraint below should not have any effect as only R1:R2 route is used
                availability_factor={"R1": {"R2": {"*": 0.8}}, "R2": {"R1": {"*": 0.1}}},
                activity_annual_max={"R1": {"R2": {"*": 24}}},
            )
        ],
        commodities=[dict(id="electricity", demand_annual=50)],
        impacts=[],
        technologies=[
            dict(
                id="coal-gen",
                operating_life=2,
                capex={"R1": {"*": 0}, "R2": {"*": 400}},
                operating_modes=[
                    dict(
                        id="generation",
                        opex_variable=5,
                        output_activity_ratio={"electricity": 1},
                    )
                ],
                capacity_activity_unit_ratio=2,
            )
        ],
    )

    model.solve(solver_name="highs")

    assert round(model.solution["NetTrade"].sel(REGION="R1", YEAR=2022).item(), 10) == 24
    assert np.round(model._m.objective.value) == 35471.0


def test_simple_trade_forced_min_activity():
    """
    2 region model, both regions have electricity demand and are able to trade with each other, but
    generating capacity can be constructed with non-zero capex in the first region (R1), and 0 cost
    in the second region (R2).

    Trade capacity additions are forced so that R2 must import energy R1, and then installs its own
    generating capacity to make up any shortfall.

    A minimum annual capacity factor of 50% is set, so installed trade capacity must be used for
    50% of the time.

    Pseudo units and a capacity_activity_unit_ratio of 2 is used.
    """
    model = Model(
        id="test-trade",
        time_definition=dict(id="years-only", years=range(2020, 2031)),
        regions=[dict(id="R1"), dict(id="R2")],
        trade=[
            dict(
                id="electricity transmission",
                commodity="electricity",
                trade_routes={"R1": {"R2": {"*": True}}},
                capex={"R1": {"R2": {"*": 100}}},
                operating_life={"R1": {"R2": {"*": 2}}},
                trade_loss={"*": {"*": {"*": 0.1}}},
                residual_capacity={"R1": {"R2": {"*": 5}}},
                capacity_additional_max={"R1": {"R2": {"*": 5}}},
                cost_of_capital={"R1": {"R2": 0.1}},
                capacity_activity_unit_ratio=2,
                capacity_factor_annual_min={"R1": {"R2": {"*": 0.5}}},
                activity_annual_min={"R1": {"R2": {"*": 5}}},
            )
        ],
        commodities=[dict(id="electricity", demand_annual=50)],
        impacts=[],
        technologies=[
            dict(
                id="coal-gen",
                operating_life=2,
                capex={"R1": {"*": 400}, "R2": {"*": 0}},
                operating_modes=[
                    dict(
                        id="generation",
                        opex_variable=5,
                        output_activity_ratio={"electricity": 1},
                    )
                ],
                capacity_activity_unit_ratio=2,
            )
        ],
    )

    model.solve(solver_name="highs")

    assert round(model.solution["NetTrade"].sel(REGION="R1", YEAR=2022).item(), 10) == 5
    assert np.round(model._m.objective.value) == 53417.0


@pytest.mark.parametrize("trade_rate, expected_cost", [(0.2, 12084.0), (0.0, 11091.0)])
def test_capital_cost_discounting_no_salvage(trade_rate, expected_cost):
    """Technology and trade capital cost discounting with zero salvage.

    operating_life equals the horizon, so both coal-gen and trade capacity are built once
    in 2020 and retire at the horizon end with no salvage. The technology financing rate
    (DiscountRateIdv 0.15) and route rate (0.2 or 0) both differ from the social rate (0.05),
    leaving an active CRF*PVAnnuity financing wedge in each capital term, isolating the
    capital-discounting behaviour from any salvage effect.
    """
    model = Model(
        id="test-capital-disc",
        time_definition=dict(id="years-only", years=range(2020, 2025)),
        regions=[dict(id="R1"), dict(id="R2")],
        cost_of_capital={"R1": {"coal-gen": 0.15}, "R2": {"coal-gen": 0.15}},
        trade=[
            dict(
                id="electricity transmission",
                commodity="electricity",
                trade_routes={"R1": {"R2": {"*": True}}},
                capex={"R1": {"R2": {"*": 100}}},
                operating_life={"R1": {"R2": {"*": 5}}},
                trade_loss={"*": {"*": {"*": 0.1}}},
                residual_capacity={"R1": {"R2": {"*": 0}}},
                capacity_additional_max={"R1": {"R2": {"*": 50}}},
                cost_of_capital={"R1": {"R2": trade_rate}},
                construct_region_pairs=True,
                capacity_activity_unit_ratio=2,
            )
        ],
        commodities=[dict(id="electricity", demand_annual=50)],
        impacts=[],
        technologies=[
            dict(
                id="coal-gen",
                operating_life=5,
                capex={"R1": {"*": 100}, "R2": {"*": 400}},
                operating_modes=[
                    dict(
                        id="generation",
                        opex_variable=5,
                        output_activity_ratio={"electricity": 1},
                    )
                ],
                capacity_activity_unit_ratio=2,
            )
        ],
    )

    model.solve(solver_name="highs")

    # single 2020 builds => no salvage on either the technology or trade capital
    ntc = model.solution["NewTradeCapacity"].sel(REGION="R1", _REGION="R2", FUEL="electricity")
    assert round(float(ntc.sel(YEAR=2020)), 4) == 27.7778
    assert float(ntc.sel(YEAR=slice(2021, 2024)).sum()) == 0

    nc = model.solution["NewCapacity"].sel(REGION="R1", TECHNOLOGY="coal-gen")
    assert round(float(nc.sel(YEAR=2020)), 4) == 52.7778
    assert round(float(nc.sel(YEAR=slice(2021, 2024)).sum()), 6) == 0

    assert np.round(model._m.objective.value) == expected_cost


@pytest.mark.parametrize(
    "discount_rate, cost_of_capital, investment, salvage",
    [
        (0.0, 0.0, 1000, 500),
        (0.0, 0.25, 10000 / 9, 5000 / 9),
        (0.25, 0.0, 900, 400),
    ],
)
def test_zero_discount_rates(discount_rate, cost_of_capital, investment, salvage):
    """Ten units of capacity are built for one year of a two-year operating life.

    The two payments are worth 2 at 0% and 1 + 1/1.25 = 1.8 at 25%. Investment
    scales by the ratio of these values at the social and financing rates.
    """
    model = Model(
        id="zero-rates",
        time_definition=dict(id="years", years=[2030]),
        regions=[dict(id="R1")],
        discount_rate=discount_rate,
        cost_of_capital=cost_of_capital,
        commodities=[dict(id="electricity", demand_annual=10)],
        impacts=[],
        technologies=[
            dict(
                id="gen",
                operating_life=2,
                capex=100,
                operating_modes=[
                    dict(id="generation", opex_variable=1, output_activity_ratio={"electricity": 1})
                ],
            )
        ],
    )

    model.solve(solver_name="highs")

    assert model.solution.CapitalInvestment.item() == pytest.approx(investment)
    assert model.solution.DiscountedSalvageValue.item() == pytest.approx(salvage)
    assert model.objective == pytest.approx(investment - salvage + 10 / (1 + discount_rate) ** 0.5)


def test_technology_salvage_value_discounting():
    """Technology salvage value with a financing rate different from the social rate.

    coal-gen has operating_life 10 but the horizon is 5 years, so the single 2020 build
    spills 5 years past the horizon and earns a sinking-fund salvage credit. cost_of_capital
    (DiscountRateIdv 0.15) differs from the social rate (0.05), so the CRF*PVAnnuity financing
    wedge feeds the salvage term while the SV1 fraction stays on the social rate. The locked
    DiscountedSalvageValue matches the closed-form sinking-fund value, so a change to either
    rate basis in the salvage path breaks this test.
    """
    model = Model(
        id="test-salvage-disc",
        time_definition=dict(id="years-only", years=range(2020, 2025)),
        regions=[dict(id="R1")],
        cost_of_capital={"R1": {"coal-gen": 0.15}},
        commodities=[dict(id="electricity", demand_annual=50)],
        impacts=[],
        technologies=[
            dict(
                id="coal-gen",
                operating_life=10,
                capex={"R1": {"*": 100}},
                operating_modes=[
                    dict(
                        id="generation",
                        opex_variable=5,
                        output_activity_ratio={"electricity": 1},
                    )
                ],
                capacity_activity_unit_ratio=2,
            )
        ],
    )

    model.solve(solver_name="highs", solution_vars="all")

    # single 2020 build, life spills past horizon => one clean salvage credit
    nc = model.solution["NewCapacity"].sel(REGION="R1", TECHNOLOGY="coal-gen")
    assert round(float(nc.sel(YEAR=2020)), 4) == 25.0
    assert round(float(nc.sel(YEAR=slice(2021, 2024)).sum()), 6) == 0

    # closed-form sinking-fund salvage: 25 * 100 * CRF(0.15) * PVAnnuity(0.05)
    #   * (1 - (1.05**5 - 1)/(1.05**10 - 1)) / 1.05**5
    assert round(float(model.solution["DiscountedSalvageValue"].sum()), 4) == 1542.8482
    assert round(float(model.solution["TotalDiscountedCost"].sum()), 4) == 3078.2071


def test_trade_masking():
    model = Model(
        id="test-trade-masking",
        time_definition=dict(id="years-only", years=range(2020, 2022)),
        regions=[dict(id="R1"), dict(id="R2")],
        impacts=[],
        commodities=[dict(id="electricity", demand_annual=1.0)],
        technologies=[
            dict(
                id="gen",
                operating_modes=[dict(id="generation", output_activity_ratio={"electricity": 1})],
            )
        ],
        trade=[
            dict(
                id="electricity transmission",
                commodity="electricity",
                trade_routes={
                    "R1": {"R2": {2020: True}},
                    "R2": {"R1": {2021: True}},
                },
            )
        ],
    )

    model._build()
    # There should be no self-trade
    assert not model._m.variables["Import"].mask.sel(REGION="R1", _REGION="R1").any()
    assert not model._m.variables["Export"].mask.sel(REGION="R2", _REGION="R2").any()
    # Import mask should be transpose of Export mask in (REGION, _REGION) dims
    assert (
        model._m.variables["Export"].mask.sel(REGION="R1").to_numpy()
        == model._m.variables["Import"].mask.sel(_REGION="R1").to_numpy()
    ).all()
    assert (
        model._m.variables["Export"].mask.sel(REGION="R2").to_numpy()
        == model._m.variables["Import"].mask.sel(_REGION="R2").to_numpy()
    ).all()
    # Masking should also be applied on constraints
    assert model._m.constraints["EBa10_EnergyBalanceEachTS4_trn"].mask is not None


def test_simple_re_target():
    """
    This model has 2 generators, solar and coal, with identical parameters except for solar having
    double the capex and is tagged as renewable using the param include_in_joint_renewable_target.

    A 20% renewable target is set.
    """
    model = Model(
        id="test-feasibility",
        renewable_production_target=0.2,
        time_definition=dict(id="years-only", years=range(2020, 2031)),
        regions=[dict(id="single-region")],
        commodities=[
            dict(id="electricity", demand_annual=25, include_in_joint_renewable_target=True)
        ],
        impacts=[],
        technologies=[
            dict(
                id="coal-gen",
                operating_life=2,
                capex=400,
                operating_modes=[
                    dict(
                        id="generation",
                        opex_variable=5,
                        output_activity_ratio={"electricity": 1},
                    )
                ],
            ),
            dict(
                id="solar-gen",
                operating_life=2,
                capex=800,
                include_in_joint_renewable_target=True,
                operating_modes=[
                    dict(
                        id="generation",
                        opex_variable=5,
                        output_activity_ratio={"electricity": 1},
                    )
                ],
            ),
        ],
    )

    model._build()

    model._m.solve(solver_name="highs")

    assert model._m.termination_condition == "optimal"
    assert np.round(model._m.objective.value) == 54671.0
    assert model._m.solution["NewCapacity"][0][1][0] == 5  # i.e. solar new capacity


def test_simple_reserve_margin():
    """
    This model has a reserve margin requirement of 20%, with only one technology able to provide
    capacity towards the reserve margin (derated so that only 50% of the capacity contributes).
    The model checks that sufficient capacity is built to meet both demand and the reserve margin
    requirement.

    40 units of expensive-tech-with-reserve-margin are built and 60 units of
    cheap-tech-without-reserve-margin are built. 50% of 40 is 20, which meets the 20% reserve margin
    requirement on the 100 units of demand.
    """

    EXPENSIVE_TECH_WITH_RESERVE_MARGIN_CAPEX = 300
    EXPENSIVE_TECH_RESERVE_MARGIN_FACTOR = 0.5
    CHEAP_TECH_WITHOUT_RESERVE_MARGIN_CAPEX = 200

    RESERVE_MARGIN = 0.2
    DEMAND_ANNUAL = 100

    model = Model(
        id="test-reserve-margin",
        reserve_margin=RESERVE_MARGIN,
        time_definition=dict(id="years-only", years=range(2020, 2031)),
        regions=[dict(id="single-region")],
        commodities=[
            dict(
                id="electricity", demand_annual=DEMAND_ANNUAL, include_in_joint_reserve_margin=True
            )
        ],
        impacts=[],
        technologies=[
            dict(
                id="expensive-tech-with-reserve-margin",
                operating_life=5,
                capex=EXPENSIVE_TECH_WITH_RESERVE_MARGIN_CAPEX,
                include_in_joint_reserve_margin=EXPENSIVE_TECH_RESERVE_MARGIN_FACTOR,
                operating_modes=[
                    dict(
                        id="generation",
                        output_activity_ratio={"electricity": 1},
                    )
                ],
            ),
            dict(
                id="cheap-tech-without-reserve-margin",
                operating_life=5,
                capex=CHEAP_TECH_WITHOUT_RESERVE_MARGIN_CAPEX,
                include_in_joint_reserve_margin=0,
                operating_modes=[
                    dict(
                        id="generation",
                        output_activity_ratio={"electricity": 1},
                    )
                ],
            ),
        ],
    )

    model._build()

    model._m.solve(solver_name="highs")

    assert model._m.termination_condition == "optimal"
    assert (
        model._m.solution["NewCapacity"]
        .sel(YEAR=2020, TECHNOLOGY="expensive-tech-with-reserve-margin")
        .item()
        * EXPENSIVE_TECH_RESERVE_MARGIN_FACTOR
        == DEMAND_ANNUAL * RESERVE_MARGIN
    )
