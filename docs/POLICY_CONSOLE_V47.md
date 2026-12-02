# v4.7 Policy Management Console

The existing Allocation & Policy tab contains separate benchmark and allocation editors, risk-limit fields, explicit preview/confirmation, and stored version history. Drafts are not policy. No automatically selected effective date, and no implicit policy approval. The research-weight copy action is draft-only. Latest version (including pending versions) is copied into a new draft, requiring a strictly later future effective date.

## One-time Supabase setup
1. Use SQL Editor as postgres. Ensure v2.7 and the corrected `sql/portfolio_policy_monitoring_v44.sql` are installed. If the previous v4.4 dollar-quoting error was repaired manually, that corrected installation suffices.
2. Execute `sql/policy_console_v47.sql`. It creates a private approver allowlist, two authenticated RPC entry points guarded by explicit auth.uid authorization, and an invoker trigger guarding direct client policy edits, deletes of the protected row and policy-bearing inserts. No user is authorized automatically and no policy is approved. No service-role key in browser. Existing portfolio RLS is not replaced.
3. Verify your own account UUID in SQL Editor:
   ```sql
   select id, email from auth.users order by created_at;
   ```
   Grant your exact verified UUID only (not all authenticated accounts):
   ```sql
   insert into policy_admin_private.approvers(user_id)
   values ('YOUR-VERIFIED-ACCOUNT-UUID'::uuid)
   on conflict (user_id) do nothing;
   ```
   Do not paste account IDs or tokens into public GitHub files. Revoke access by deleting that UUID from the private allowlist in SQL Editor. The administrator/service-role can still bypass these application controls; this is not immutable storage.
4. Refresh the site and open Allocation & Policy. The console reads policy JSON directly, even when no private report is present. Choose a new version, set all weights/bands and optional limits, choose effective date, preview, check confirmation, approve. The server revalidates inputs and prior envelope CAS; stale drafts cannot overwrite another version. No ledger or NAV writes from the approval RPC.
5. After approval the v2.7 trigger invalidates the previous report. Run Update Private Performance Attribution manually on main, then reload the site. Report recalculation is not performed in the browser. Policy effective date and report NAV date are distinct; official benchmark scope still starts at eligible opening NAV boundaries. Policy monitoring remains research-only and no trades are placed.

The PostgreSQL integration fixture exercises permissions, prior-version CAS, independent histories, invalidation, and normal ledger upsert on disposable data. CI is not a substitute for authenticating and validating your production setup.
