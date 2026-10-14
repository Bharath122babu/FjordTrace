# Public project review, 15 October 2026

Read-only source inspection; no external project code or tests were executed.
The inspected repositories were not verified as the repositories of leaderboard
leaders Nikita or Devansh. Their public builder URLs were unavailable during this
review. No code licence file was found in the two inspected checkouts; we learn
from the design and implement our own changes rather than copying source.

| Project | Inspected revision | Evidence and useful lesson |
|---|---|---|
| [Navadeep Signalpost](https://github.com/navadeep-17/signal-post) | `72f1bf2892ec1c1e35674aa383433c9a37afdaca` | Its [synthesis module](https://github.com/navadeep-17/signal-post/blob/72f1bf2892ec1c1e35674aa383433c9a37afdaca/src/norway_company_agent/synthesis.py) builds sections and decision items from published canonical facts, keeping evidence references and unknowns. Useful: improve our generic summary with source-backed financial periods, leadership and explicit gaps. |
| Same project | Same revision | Its [product builder](https://github.com/navadeep-17/signal-post/blob/72f1bf2892ec1c1e35674aa383433c9a37afdaca/scripts/build_current_product.py) provides profile exploration and a descriptive side-by-side comparison. Useful: comparison and claim-level inspection are separate user tasks. |
| Same project | Same revision | Its [source declaration](https://github.com/navadeep-17/signal-post/blob/72f1bf2892ec1c1e35674aa383433c9a37afdaca/docs/SUBMISSION_SOURCE_RIGHTS.md) distinguishes official registry changes/support awards from company-authored news, and declared social URLs from platform activity. We preserve those semantic boundaries. |
| Same project | Same revision | Its [identity module](https://github.com/navadeep-17/signal-post/blob/72f1bf2892ec1c1e35674aa383433c9a37afdaca/src/norway_company_agent/identity.py) checks explicit legal identifiers and website-owner conflict statements. Useful: a matching identifier elsewhere in a document must not excuse an explicit conflicting owner. Numeric confidence constants in that implementation are not independently calibrated proof. |
| [Jaswanth Signalpost](https://github.com/Jaswanth-dev-69/signalpost) | `aeb40da9919983b92afb9d43f1157b2613063afb` | Its [identity module](https://github.com/Jaswanth-dev-69/signalpost/blob/aeb40da9919983b92afb9d43f1157b2613063afb/src/norway_company_agent/identity.py) has name/municipality corroboration paths. We do not relax FjordTrace's exact organisation-number gate based on this alone. |
| Same project | Same revision | Its [final report](https://github.com/Jaswanth-dev-69/signalpost/blob/aeb40da9919983b92afb9d43f1157b2613063afb/FINAL_REPORT.md) makes local score estimates based on assumed field weights. Those estimates are not official scores, and its declared request count must be reconciled with the actual supplied budget. |

[Builderr's published board](https://www.builderr.ai/challenges/signalpost), reviewed
5 October, lists a top score of 60.80 and no qualified entry. It lists Jaswanth at
53.04 and Navadeep v8 at 49.99. The reviewed repository revisions may differ from
the versions scored on that date; those numbers do not establish how the current
code would score. The board is an official reported result; repository readiness
or qualification language is not an official 65-point certification.

The immediate low-cost change is a deterministic brief using only FjordTrace's
published facts. Further work should improve permitted external discovery,
exact evidence spans, independent semantic review and usable comparison. Adding
support/registry-event collectors requires separate source validation; they must
not substitute for jobs or company news.
