"""kstack-watch never reports READY for changed pins or incomplete evidence."""
from argparse import Namespace
from pathlib import Path
import runpy
import unittest

watch = runpy.run_path(str(Path(__file__).resolve().parents[1]
                           / "skills/kstack-finish/scripts/kstack-watch"))["watch"]
HEAD, TIP = "a" * 40, "b" * 40
ARGS = Namespace(command="status", deadline=None, expect_head=HEAD,
                 expect_base_ref="main", expect_base_sha=TIP, expect_check=["build"])
BUILD = dict(__typename="CheckRun", name="build", status="COMPLETED", conclusion="SUCCESS")


def page(checks=(BUILD,), threads=(), more=False, head=HEAD, tip=TIP, reviews=(), **fields):
    def connection(nodes, more=False):
        return dict(nodes=list(nodes), pageInfo=dict(hasNextPage=more, endCursor="next"))

    commit = dict(oid=head, statusCheckRollup=dict(contexts=connection(checks)))
    pr = dict(state="OPEN", isDraft=False, headRefOid=head, baseRefName="main",
              baseRef=dict(target=dict(oid=tip)), mergeable="MERGEABLE", mergeStateStatus="CLEAN",
              reviewDecision=None, mergeQueueEntry=None, commits=dict(nodes=[dict(commit=commit)]),
              reviewThreads=connection(threads, more), latestOpinionatedReviews=connection(reviews))
    pr.update(fields)
    return dict(data=dict(repository=dict(pullRequest=pr)))


class Watch(unittest.TestCase):
    def test_pinned_decisions(self):
        unresolved = [dict(isResolved=False)]
        for expected, pages in (
                ("READY", [page()]),
                ("CHANGED", [page(head=TIP)]),
                ("CHANGED", [page(tip=HEAD)]),
                ("FAILING", [page(checks=[dict(BUILD, conclusion="FAILURE")])]),
                ("FAILING", [page(checks=[dict(BUILD, name="lint")])]),  # build is missing
                ("FAILING", [page(threads=[dict(isResolved=True)], more=True), page(threads=unresolved)]),
                ("PENDING", [page(mergeQueueEntry=dict(id="q"))]),
                ("PENDING", [page(reviewDecision="REVIEW_REQUIRED")]),
                ("PENDING", [page(checks=[dict(BUILD, status="IN_PROGRESS", conclusion=None)])]),
                ("FAILING", [page(reviewDecision="CHANGES_REQUESTED")]),
                ("FAILING", [page(reviews=[dict(state="CHANGES_REQUESTED")])]),
                ("FAILING", [page(isDraft=True)]),
                ("CHANGED", [page(mergeStateStatus="BEHIND")]),
                ("CLOSED", [page(state="CLOSED")]),
                ("UNKNOWN", [dict(page(), errors=["partial"])])):
            result = watch(ARGS, clock=lambda: 0, read=lambda *_: pages.pop(0))
            self.assertEqual(result["decision"], expected, result)
        no_ci = Namespace(**dict(vars(ARGS), expect_check=[]))
        self.assertEqual(watch(no_ci, read=lambda *_: page(checks=[]))["decision"], "NO_CI")


if __name__ == "__main__":
    unittest.main()
