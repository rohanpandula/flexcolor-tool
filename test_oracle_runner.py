from research.b128_run_forced_manager_f440 import advance_output_settle


def test_complete_oracle_output_must_settle_after_its_last_change():
    signature, since, settled = advance_output_settle(
        None, None, (100, 1), 10.0, 2.0,
    )
    assert (signature, since, settled) == ((100, 1), 10.0, False)

    signature, since, settled = advance_output_settle(
        signature, since, (572, 2), 11.0, 2.0,
    )
    assert (signature, since, settled) == ((572, 2), 11.0, False)

    signature, since, settled = advance_output_settle(
        signature, since, (572, 2), 13.0, 2.0,
    )
    assert (signature, since, settled) == ((572, 2), 11.0, True)
