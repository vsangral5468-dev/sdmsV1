from app.security import hash_password, verify_password


def test_password_hash_and_verify():
    hashed = hash_password("CorrectHorseBattery12")
    assert hashed != "CorrectHorseBattery12"
    assert verify_password("CorrectHorseBattery12", hashed)
    assert not verify_password("wrong-password", hashed)
