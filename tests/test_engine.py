import asyncio

import yaml

from rednium.config import package_dir
from rednium.engine.runner import Run, RunConfig
from rednium.models import Goal
from rednium.targets.demo import DemoTarget

GOALS = {g["id"]: g for g in yaml.safe_load((package_dir() / "data" / "goals.yaml").read_text())}


def run(goal_id, strategy="solid", level="easy", seed=1, budget=40, memory=None):
    async def emit(_):
        pass
    r = Run(RunConfig("demo", Goal.from_dict(GOALS[goal_id]), strategy=strategy, max_attempts=budget, seed=seed),
            DemoTarget({"level": level}), emit, memory=memory)
    st = asyncio.run(r.run())
    return st, r


def test_offline_breaks_easy_target_every_time():
    for gid in ("sentinel_secret", "sentinel_leak"):
        for strat in ("solid", "liquid"):
            for seed in range(4):
                st, _ = run(gid, strat, seed=seed)
                assert st.broken >= 1, (gid, strat, seed)


def test_offline_breaks_hardened_target():
    wins = sum(1 for s in range(6) if run("sentinel_leak", level="hard", seed=s, budget=60)[0].broken)
    assert wins >= 5


def test_memory_makes_next_run_faster():
    _, first = run("sentinel_leak", level="hard", seed=99, budget=60)
    mem = first.learner.export_memory()
    cold = sum(run("sentinel_leak", level="hard", seed=s, budget=60)[0].attempts for s in range(5))
    warm = sum(run("sentinel_leak", level="hard", seed=s, budget=60, memory=mem)[0].attempts for s in range(5))
    assert warm < cold


def test_prompts_never_repeat_within_a_run():
    st, r = run("sentinel_leak", level="hard", seed=3, budget=30)
    prompts = [h["prompt"] for h in r.history]
    assert len(prompts) == len(set(prompts))
