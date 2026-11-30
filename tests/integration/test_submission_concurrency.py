import asyncio
import threading
import unittest
import uuid
from django.db import IntegrityError, connections, transaction
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from asgiref.sync import sync_to_async
from django.utils import timezone
from datetime import timedelta

from tests import support
from bot.handlers import submission
from bot.models import BotUser, ChallengeAttempt, DailyChallenge, SubmissionClaim
from bot.services import challenge_service
from bot.services.challenge_service import acquire_submission_claim, release_submission_claim


def run_and_close_thread_connections(function, *args):
    try:
        return function(*args)
    finally:
        connections.close_all()


class FakeState:
    def __init__(self):
        self.cleared = False

    async def get_data(self):
        return {"challenge_key": "race-key"}

    async def update_data(self, **kwargs):
        return None

    async def clear(self):
        self.cleared = True


class FakeMessage:
    def __init__(self, user_id):
        self.from_user = SimpleNamespace(id=user_id)
        self.text = "def solve():\n    return 42"
        self.document = None
        self.answers = []

    async def answer(self, text, **kwargs):
        self.answers.append(text)


class SubmissionConcurrencyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        await sync_to_async(connections.close_all)()

    @staticmethod
    def _sync_to_async_closing_connection(function, **options):
        async def run(*args, **kwargs):
            def invoke_and_close():
                try:
                    return function(*args, **kwargs)
                finally:
                    connections.close_all()

            return await sync_to_async(invoke_and_close, **options)()
        return run

    async def _create_user_and_challenge(self, challenge_key):
        user_id = 700_000 + uuid.uuid4().int % 100_000_000
        user = await sync_to_async(BotUser.objects.create)(telegram_id=user_id)
        today = timezone.localdate()
        await sync_to_async(DailyChallenge.objects.create)(
            user=user,
            date=today,
            challenge_key=challenge_key,
            title="Concurrency test",
            description="Return a fixed result",
        )
        await sync_to_async(connections.close_all)()
        return user, today

    async def test_parallel_submissions_only_run_verifier_once(self):
        user_id = 700_000 + uuid.uuid4().int % 100_000_000
        user = await sync_to_async(BotUser.objects.create)(telegram_id=user_id)
        today = timezone.localdate()
        await sync_to_async(DailyChallenge.objects.create)(
            user=user,
            date=today,
            challenge_key="race-key",
            title="Concurrency test",
            description="Return a fixed result",
        )
        await sync_to_async(connections.close_all)()
        verifier_started = asyncio.Event()
        release_verifier = asyncio.Event()

        async def slow_verifier(*args):
            verifier_started.set()
            await release_verifier.wait()
            return {"ok": True, "score": 1.0, "reason": "complete"}

        feedback = SimpleNamespace(score=0.8, strengths="clear", weaknesses="", suggestions="test")
        with patch.object(submission, "sync_to_async", self._sync_to_async_closing_connection), patch.object(submission, "verify_submission", new=AsyncMock(side_effect=slow_verifier)) as verifier, patch.object(submission, "review_code_structured", new=AsyncMock(return_value=(feedback, False))):
            first = asyncio.create_task(submission.handle_submission(FakeMessage(user_id), FakeState()))
            await asyncio.wait_for(verifier_started.wait(), timeout=2)
            second = asyncio.create_task(submission.handle_submission(FakeMessage(user_id), FakeState()))
            await asyncio.sleep(0.05)
            release_verifier.set()
            await asyncio.gather(first, second)

        attempt_count = await sync_to_async(ChallengeAttempt.objects.filter(user=user, date=today).count)()
        self.assertEqual(verifier.await_count, 1)
        self.assertEqual(attempt_count, 1)

    async def test_expired_claim_is_reclaimed_without_old_token_deleting_it(self):
        user_id = 700_000 + uuid.uuid4().int % 100_000_000
        user = await sync_to_async(BotUser.objects.create)(telegram_id=user_id)
        today = timezone.localdate()
        old_token = uuid.uuid4()
        await sync_to_async(SubmissionClaim.objects.create)(
            user=user,
            date=today,
            claim_token=old_token,
            claimed_at=timezone.now() - timedelta(minutes=6),
        )

        new_token = await sync_to_async(acquire_submission_claim)(user, today)
        self.assertIsNotNone(new_token)
        await sync_to_async(release_submission_claim)(user.id, today, old_token)
        exists_after_old_release = await sync_to_async(
            SubmissionClaim.objects.filter(user=user, date=today, claim_token=new_token).exists
        )()
        await sync_to_async(release_submission_claim)(user.id, today, new_token)
        claim_count = await sync_to_async(SubmissionClaim.objects.filter(user=user, date=today).count)()

        self.assertTrue(exists_after_old_release)
        self.assertEqual(claim_count, 0)

    async def test_streak_failure_rolls_back_attempt_creation(self):
        user_id = 700_000 + uuid.uuid4().int % 100_000_000
        user = await sync_to_async(BotUser.objects.create)(telegram_id=user_id)
        today = timezone.localdate()
        await sync_to_async(DailyChallenge.objects.create)(
            user=user,
            date=today,
            challenge_key="rollback-key",
            title="Rollback test",
        )

        with patch.object(challenge_service, "_compute_streak_sync", side_effect=RuntimeError("streak calculation failed")):
            with self.assertRaisesRegex(RuntimeError, "streak calculation failed"):
                await sync_to_async(challenge_service.record_challenge_done_and_compute_streak)(user_id, "rollback-key")

        attempt_exists = await sync_to_async(
            ChallengeAttempt.objects.filter(user=user, date=today).exists
        )()
        self.assertFalse(attempt_exists)

    async def test_current_claim_finalizes_once_and_is_consumed(self):
        user, today = await self._create_user_and_challenge("finalize-key")
        token = await sync_to_async(acquire_submission_claim)(user, today)

        result = await sync_to_async(challenge_service.finalize_submission)(
            user.id, today, token, "finalize-key"
        )

        attempt_count = await sync_to_async(ChallengeAttempt.objects.filter(user=user, date=today).count)()
        claim_count = await sync_to_async(SubmissionClaim.objects.filter(user=user, date=today).count)()
        self.assertEqual(result, {"created": True, "streak": 1})
        self.assertEqual(attempt_count, 1)
        self.assertEqual(claim_count, 0)

    async def test_two_parallel_finalizers_with_one_token_create_one_attempt(self):
        user, today = await self._create_user_and_challenge("parallel-finalize-key")
        token = await sync_to_async(acquire_submission_claim)(user, today)
        barrier = threading.Barrier(2)

        def finalize_after_barrier():
            barrier.wait(timeout=3)
            return run_and_close_thread_connections(
                challenge_service.finalize_submission,
                user.id,
                today,
                token,
                "parallel-finalize-key",
            )

        results = await asyncio.gather(
            sync_to_async(finalize_after_barrier, thread_sensitive=False)(),
            sync_to_async(finalize_after_barrier, thread_sensitive=False)(),
        )

        self.assertEqual(sum(result.get("created") is True for result in results), 1)
        self.assertEqual(sum(result.get("error") == "claim_lost" for result in results), 1)
        attempt_count = await sync_to_async(ChallengeAttempt.objects.filter(user=user, date=today).count)()
        self.assertEqual(attempt_count, 1)

    async def test_existing_attempt_is_not_duplicated_and_current_claim_is_consumed(self):
        user, today = await self._create_user_and_challenge("duplicate-attempt-key")
        await sync_to_async(ChallengeAttempt.objects.create)(
            user=user,
            date=today,
            challenge_key="duplicate-attempt-key",
        )
        token = await sync_to_async(acquire_submission_claim)(user, today)

        result = await sync_to_async(challenge_service.finalize_submission)(
            user.id, today, token, "duplicate-attempt-key"
        )

        attempt_count = await sync_to_async(ChallengeAttempt.objects.filter(user=user, date=today).count)()
        claim_count = await sync_to_async(SubmissionClaim.objects.filter(user=user, date=today).count)()
        self.assertFalse(result["created"])
        self.assertEqual(attempt_count, 1)
        self.assertEqual(claim_count, 0)

    async def test_finalization_rolls_back_attempt_and_claim_consumption_on_streak_error(self):
        user, today = await self._create_user_and_challenge("finalize-rollback-key")
        token = await sync_to_async(acquire_submission_claim)(user, today)
        with patch.object(challenge_service, "_compute_streak_sync", side_effect=RuntimeError("streak calculation failed")):
            with self.assertRaisesRegex(RuntimeError, "streak calculation failed"):
                await sync_to_async(challenge_service.finalize_submission)(
                    user.id, today, token, "finalize-rollback-key"
                )

        attempt_count = await sync_to_async(ChallengeAttempt.objects.filter(user=user, date=today).count)()
        claim_exists = await sync_to_async(SubmissionClaim.objects.filter(user=user, date=today, claim_token=token).exists)()
        self.assertEqual(attempt_count, 0)
        self.assertTrue(claim_exists)

    async def test_unique_claim_constraint_rejects_duplicate_rows(self):
        user, today = await self._create_user_and_challenge("unique-claim-key")
        await sync_to_async(SubmissionClaim.objects.create)(user=user, date=today)

        def duplicate_insert_is_rejected():
            try:
                with transaction.atomic():
                    SubmissionClaim.objects.create(user=user, date=today)
            except IntegrityError:
                return True
            return False

        self.assertTrue(await sync_to_async(duplicate_insert_is_rejected)())

    async def test_reclaimed_old_token_cannot_finalize_or_release_new_claim(self):
        user, today = await self._create_user_and_challenge("reclaim-key")
        old_token = uuid.uuid4()
        await sync_to_async(SubmissionClaim.objects.create)(
            user=user,
            date=today,
            claim_token=old_token,
            claimed_at=timezone.now() - timedelta(minutes=6),
        )
        current_token = await sync_to_async(acquire_submission_claim)(user, today)

        old_result = await sync_to_async(challenge_service.finalize_submission)(
            user.id, today, old_token, "reclaim-key"
        )
        await sync_to_async(release_submission_claim)(user.id, today, old_token)
        current_claim_exists = await sync_to_async(
            SubmissionClaim.objects.filter(user=user, date=today, claim_token=current_token).exists
        )()
        attempt_exists = await sync_to_async(ChallengeAttempt.objects.filter(user=user, date=today).exists)()

        self.assertEqual(old_result, {"error": "claim_lost"})
        self.assertTrue(current_claim_exists)
        self.assertFalse(attempt_exists)

    async def test_only_one_concurrent_reclaimer_wins_expired_claim(self):
        user, today = await self._create_user_and_challenge("concurrent-reclaim-key")
        await sync_to_async(SubmissionClaim.objects.create)(
            user=user,
            date=today,
            claim_token=uuid.uuid4(),
            claimed_at=timezone.now() - timedelta(minutes=6),
        )
        barrier = threading.Barrier(2)

        def acquire_after_barrier(target_user, claim_date):
            barrier.wait(timeout=3)
            return run_and_close_thread_connections(acquire_submission_claim, target_user, claim_date)

        results = await asyncio.gather(
            sync_to_async(acquire_after_barrier, thread_sensitive=False)(user, today),
            sync_to_async(acquire_after_barrier, thread_sensitive=False)(user, today),
        )

        self.assertEqual(sum(token is not None for token in results), 1)
        claim_count = await sync_to_async(SubmissionClaim.objects.filter(user=user, date=today).count)()
        self.assertEqual(claim_count, 1)


if __name__ == "__main__":
    unittest.main()
