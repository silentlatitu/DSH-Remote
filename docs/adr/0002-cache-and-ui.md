# ADR 0002: Cache and native UI choices

Session and history reads use persistent stale-while-revalidate caching. Fresh TTLs are 60 and eight seconds; stale values survive DSH outages for up to 12 hours. Writes invalidate related entries before responding. Disk writes use temporary files and atomic replacement.

Android keeps a single-activity native view implementation to avoid an AndroidX dependency. Chat renders at most 200 rows and retains 600 messages. HarmonyOS uses the same HTTP protocol in ArkTS. A future modularization can separate networking, chat, and settings without changing the contract.
