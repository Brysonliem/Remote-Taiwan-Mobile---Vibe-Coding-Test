import asyncio
import datetime
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("task_scheduler")


class ActionStrategy(ABC):
    @abstractmethod
    def execute(self, user: str, target: str, params: Dict[str, Any]) -> None:
        raise NotImplementedError


class SyncAction(ActionStrategy):
    def execute(self, user: str, target: str, params: Dict[str, Any]) -> None:
        logger.info(f"Syncing data for {user} to {target} params={params}")


class BackupAction(ActionStrategy):
    def execute(self, user: str, target: str, params: Dict[str, Any]) -> None:
        logger.info(f"Backing up data for {user} to {target} params={params}")


class DeleteAction(ActionStrategy):
    def execute(self, user: str, target: str, params: Dict[str, Any]) -> None:
        logger.info(f"Deleting {target} for {user} params={params}")


class ActionRegistry:
    def __init__(self) -> None:
        self._actions: Dict[str, ActionStrategy] = {}

    def register(self, name: str, strategy: ActionStrategy) -> None:
        self._actions[name] = strategy

    def get(self, name: str) -> ActionStrategy:
        if name not in self._actions:
            raise ValueError(f"Unknown action: {name}")
        return self._actions[name]


@dataclass
class Task:
    user: str
    time: str
    action: str
    target: str
    params: Dict[str, Any] = field(default_factory=dict)


class UserQuotaManager:
    def __init__(self) -> None:
        self._quotas: Dict[str, int] = {}
        self._executed: Dict[str, int] = {}

    def add_user(self, user: str, quota: int) -> None:
        self._quotas[user] = quota
        self._executed.setdefault(user, 0)

    def has_quota(self, user: str) -> bool:
        if user not in self._quotas:
            raise ValueError(f"Unknown user: {user}")
        return self._executed[user] < self._quotas[user]

    def consume(self, user: str) -> None:
        self._executed[user] += 1

    def remaining(self, user: str) -> int:
        return self._quotas[user] - self._executed[user]


class TaskExecutor:
    def __init__(self, registry: ActionRegistry, quota_manager: UserQuotaManager) -> None:
        self._registry = registry
        self._quota_manager = quota_manager

    def execute(self, task: Task) -> bool:
        try:
            if not self._quota_manager.has_quota(task.user):
                logger.warning(f"{task.user} exceeded quota, skipping '{task.action}' on {task.target}")
                return False
            strategy = self._registry.get(task.action)
            strategy.execute(task.user, task.target, task.params)
            self._quota_manager.consume(task.user)
            return True
        except Exception as e:
            logger.error(f"Failed executing task action={task.action} user={task.user}: {e}")
            return False


class Scheduler:
    def __init__(self, executor: TaskExecutor) -> None:
        self._executor = executor
        self._tasks: List[Task] = []

    def add_task(self, task: Task) -> None:
        self._tasks.append(task)

    def run_once(self, now: Optional[str] = None) -> None:
        now = now or datetime.datetime.now().strftime('%H:%M')
        for task in self._tasks:
            if task.time == now:
                self._executor.execute(task)


class AsyncScheduler:
    def __init__(self, executor: TaskExecutor) -> None:
        self._executor = executor
        self._tasks: List[Task] = []

    def add_task(self, task: Task) -> None:
        self._tasks.append(task)

    async def _run_task(self, task: Task) -> None:
        await asyncio.to_thread(self._executor.execute, task)

    async def run_once(self, now: Optional[str] = None) -> None:
        now = now or datetime.datetime.now().strftime('%H:%M')
        matching = [t for t in self._tasks if t.time == now]
        await asyncio.gather(*(self._run_task(t) for t in matching))


def build_default_registry() -> ActionRegistry:
    registry = ActionRegistry()
    registry.register('sync', SyncAction())
    registry.register('backup', BackupAction())
    registry.register('delete', DeleteAction())
    return registry


def main() -> None:
    quota_manager = UserQuotaManager()
    quota_manager.add_user('alice', 3)
    quota_manager.add_user('bob', 5)

    registry = build_default_registry()
    executor = TaskExecutor(registry, quota_manager)
    scheduler = Scheduler(executor)

    scheduler.add_task(Task(user='alice', time='12:00', action='sync', target='/data/x', params={'mode': 'full'}))
    scheduler.add_task(Task(user='bob', time='12:00', action='backup', target='/srv/y'))
    scheduler.add_task(Task(user='alice', time='12:00', action='delete', target='/tmp/z'))
    scheduler.add_task(Task(user='alice', time='12:00', action='sync', target='/data/w', params={'mode': 'incremental'}))

    scheduler.run_once(now='12:00')


async def main_async() -> None:
    quota_manager = UserQuotaManager()
    quota_manager.add_user('alice', 3)
    quota_manager.add_user('bob', 5)

    registry = build_default_registry()
    executor = TaskExecutor(registry, quota_manager)
    scheduler = AsyncScheduler(executor)

    scheduler.add_task(Task(user='alice', time='12:00', action='sync', target='/data/x'))
    scheduler.add_task(Task(user='bob', time='12:00', action='backup', target='/srv/y'))
    scheduler.add_task(Task(user='alice', time='12:00', action='delete', target='/tmp/z'))

    await scheduler.run_once(now='12:00')


if __name__ == '__main__':
    main()
