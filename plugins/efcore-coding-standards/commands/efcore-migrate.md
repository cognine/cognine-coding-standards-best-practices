---
description: Walk through the safe EF Core migration workflow - create, review, and apply the migration, asking once whether the target is local or shared/production before running database update.
argument-hint: <MigrationName>
---

Walk through the full migration workflow from the `efcore-migrations` skill for a migration
named `$1` (ask for a descriptive verb-phrase name first if it wasn't given, e.g.
`AddEmployeePhotoUrl`, not something vague).

1. Add the migration:
   ```
   dotnet ef migrations add $1 --project <Infrastructure project> --startup-project <Web project>
   ```
2. **Open and read the generated migration `.cs` file before doing anything else.** Check
   specifically for an unintended drop-and-recreate operation where a simple column
   rename/add was intended — EF Core sometimes generates one when it can't infer intent.
   Report what the migration will actually do in plain terms.
3. Ask the user: "Should I apply this migration to your **local development** database, or is
   this migration destined for a **shared/production** database right now?"
   - This question only needs asking once per session — if you've already confirmed local
     earlier in this conversation, skip straight to step 4a.
4. Based on the answer:
   - **(a) Local:** run
     ```
     CONFIRMED_LOCAL_DB=1 dotnet ef database update --project <Infrastructure project> --startup-project <Web project>
     ```
     (the `CONFIRMED_LOCAL_DB=1` prefix is required — the migration-safety hook blocks the
     plain command until this confirmation has been given).
   - **(b) Shared/production:** do **not** run `database update`. Instead generate the
     idempotent script for DBA review:
     ```
     dotnet ef migrations script --idempotent --output Scripts/<descriptive-name>.sql
     ```
     and tell the user the script is ready to hand to the DBA review process — this is the
     only approved path for shared/production schema changes.
5. Remind the user of the branching rule: this migration must be committed in the **same
   branch and ideally the same commit** as the entity change that produced it (see
   `efcore-branching-strategy`), and the commit message must follow
   `<TICKET-ID>: <type>: <description>`.
