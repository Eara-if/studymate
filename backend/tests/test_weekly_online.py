def test_weekly_import():
    from app.db import Base
    from app.seed import seed_catalog
    from app.models import User,Attempt
    from sqlalchemy.orm import Session
    from scripts.weekly_demo_online import run
    import app.reports.service,app.planning.store
    from sqlalchemy import create_engine
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        seed_catalog(db)
        db.commit()
    run(engine,False)
    with Session(engine) as db:
        assert not db.get(User,"weekly_demo") and not db.query(Attempt).count()
    run(engine,True)
    try: run(engine,True)
    except SystemExit as e: assert "already exists" in str(e)
    else: raise AssertionError()
    with Session(engine) as db: assert db.query(Attempt).count() > 0
