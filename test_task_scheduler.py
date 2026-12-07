import asyncio
import unittest

from task_scheduler import (
    ActionRegistry,
    AsyncScheduler,
    BackupAction,
    DeleteAction,
    Scheduler,
    SyncAction,
    Task,
    TaskExecutor,
    UserQuotaManager,
    build_default_registry,
)


class RecordingAction:
    def __init__(self):
        self.calls = []

    def execute(self, user, target, params):
        self.calls.append((user, target, params))


class FailingAction:
    def execute(self, user, target, params):
        raise RuntimeError("boom")


class UserQuotaManagerTests(unittest.TestCase):
    def test_has_quota_true_when_under_limit(self):
        manager = UserQuotaManager()
        manager.add_user('alice', 2)
        self.assertTrue(manager.has_quota('alice'))

    def test_has_quota_false_when_exhausted(self):
        manager = UserQuotaManager()
        manager.add_user('alice', 1)
        manager.consume('alice')
        self.assertFalse(manager.has_quota('alice'))

    def test_unknown_user_raises(self):
        manager = UserQuotaManager()
        with self.assertRaises(ValueError):
            manager.has_quota('ghost')

    def test_remaining_decreases_after_consume(self):
        manager = UserQuotaManager()
        manager.add_user('bob', 5)
        manager.consume('bob')
        manager.consume('bob')
        self.assertEqual(manager.remaining('bob'), 3)


class ActionRegistryTests(unittest.TestCase):
    def test_register_and_get(self):
        registry = ActionRegistry()
        action = RecordingAction()
        registry.register('custom', action)
        self.assertIs(registry.get('custom'), action)

    def test_unknown_action_raises(self):
        registry = ActionRegistry()
        with self.assertRaises(ValueError):
            registry.get('missing')

    def test_default_registry_has_builtin_actions(self):
        registry = build_default_registry()
        self.assertIsInstance(registry.get('sync'), SyncAction)
        self.assertIsInstance(registry.get('backup'), BackupAction)
        self.assertIsInstance(registry.get('delete'), DeleteAction)


class TaskExecutorTests(unittest.TestCase):
    def setUp(self):
        self.quota_manager = UserQuotaManager()
        self.quota_manager.add_user('alice', 2)
        self.registry = ActionRegistry()
        self.action = RecordingAction()
        self.registry.register('custom', self.action)
        self.executor = TaskExecutor(self.registry, self.quota_manager)

    def test_execute_runs_action_and_consumes_quota(self):
        task = Task(user='alice', time='12:00', action='custom', target='/x', params={'a': 1})
        result = self.executor.execute(task)
        self.assertTrue(result)
        self.assertEqual(self.action.calls, [('alice', '/x', {'a': 1})])
        self.assertEqual(self.quota_manager.remaining('alice'), 1)

    def test_execute_blocks_when_quota_exceeded(self):
        self.quota_manager.consume('alice')
        self.quota_manager.consume('alice')
        task = Task(user='alice', time='12:00', action='custom', target='/x')
        result = self.executor.execute(task)
        self.assertFalse(result)
        self.assertEqual(self.action.calls, [])

    def test_execute_handles_unknown_action_without_raising(self):
        task = Task(user='alice', time='12:00', action='missing', target='/x')
        result = self.executor.execute(task)
        self.assertFalse(result)

    def test_execute_handles_unknown_user_without_raising(self):
        task = Task(user='ghost', time='12:00', action='custom', target='/x')
        result = self.executor.execute(task)
        self.assertFalse(result)

    def test_execute_handles_action_exception_without_raising(self):
        self.registry.register('failing', FailingAction())
        task = Task(user='alice', time='12:00', action='failing', target='/x')
        result = self.executor.execute(task)
        self.assertFalse(result)
        self.assertEqual(self.quota_manager.remaining('alice'), 2)


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.quota_manager = UserQuotaManager()
        self.quota_manager.add_user('alice', 5)
        self.quota_manager.add_user('bob', 5)
        self.registry = ActionRegistry()
        self.action = RecordingAction()
        self.registry.register('custom', self.action)
        self.executor = TaskExecutor(self.registry, self.quota_manager)
        self.scheduler = Scheduler(self.executor)

    def test_runs_only_matching_time(self):
        self.scheduler.add_task(Task(user='alice', time='12:00', action='custom', target='/a'))
        self.scheduler.add_task(Task(user='bob', time='13:00', action='custom', target='/b'))
        self.scheduler.run_once(now='12:00')
        self.assertEqual(self.action.calls, [('alice', '/a', {})])

    def test_single_user_can_have_multiple_tasks(self):
        self.scheduler.add_task(Task(user='alice', time='12:00', action='custom', target='/a'))
        self.scheduler.add_task(Task(user='alice', time='12:00', action='custom', target='/b'))
        self.scheduler.run_once(now='12:00')
        self.assertEqual(
            self.action.calls,
            [('alice', '/a', {}), ('alice', '/b', {})],
        )

    def test_quota_blocks_further_tasks_same_run(self):
        self.quota_manager.add_user('alice', 1)
        self.scheduler.add_task(Task(user='alice', time='12:00', action='custom', target='/a'))
        self.scheduler.add_task(Task(user='alice', time='12:00', action='custom', target='/b'))
        self.scheduler.run_once(now='12:00')
        self.assertEqual(self.action.calls, [('alice', '/a', {})])


class AsyncSchedulerTests(unittest.TestCase):
    def test_runs_matching_tasks_concurrently(self):
        quota_manager = UserQuotaManager()
        quota_manager.add_user('alice', 5)
        quota_manager.add_user('bob', 5)
        registry = ActionRegistry()
        action = RecordingAction()
        registry.register('custom', action)
        executor = TaskExecutor(registry, quota_manager)
        scheduler = AsyncScheduler(executor)

        scheduler.add_task(Task(user='alice', time='12:00', action='custom', target='/a'))
        scheduler.add_task(Task(user='bob', time='12:00', action='custom', target='/b'))
        scheduler.add_task(Task(user='alice', time='13:00', action='custom', target='/c'))

        asyncio.run(scheduler.run_once(now='12:00'))

        called_targets = {call[1] for call in action.calls}
        self.assertEqual(called_targets, {'/a', '/b'})


if __name__ == '__main__':
    unittest.main()
