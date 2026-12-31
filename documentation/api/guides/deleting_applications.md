# Deleting API applications

Use this procedure for both application closures and requests to delete
registration data. Reply to requests about personal data or GDPR within one
month of receiving them.

1. Check the Openverse inbox every week, including the Spam folder.
2. In Django admin, open "O auth2 registrations". Find the requested application
   by client ID or email. Check the exact registered address and client ID. If
   the link is missing or ambiguous, stop and ask an API maintainer to reconcile
   the records. Never choose an application by name alone.
3. Start a **new email** to the address in the registration. Ignore the original
   message's Reply-To and CC fields. List only the requested applications and
   their client IDs. Explain that deletion permanently removes the credentials
   and ask the owner to reply confirming the specific client IDs. Never ask for
   a client secret or identification document.
4. Wait for an explicit reply from the registered address in that new thread.
   Without confirmation, leave the records unchanged. If the owner wants to add
   another application, repeat the check for that application.
5. Reopen the registration and compare the address and client ID with the
   confirmation. Stop if either changed. Select "Delete" and check the client ID
   again before confirming. This cannot be undone.
6. Check the Openverse inbox for the deletion receipt. Keep the client ID and
   deletion time with the request. If delivery failed, send the receipt manually
   to the registered address and retain a copy.

Forward requests about WordPress.org accounts, legal complaints, ownership
disputes and requests that you think we should refuse to `dpo@wordpress.org`.

## After restoring a database backup

Before reopening API access, review the deletion receipts and manual records
since the backup. Repeat a deletion only when the restored client ID and
registered address match the record. Skip absent clients. A new application can
reuse the same name and email. Leave it intact if its client ID differs.

## Check the procedure in staging

Use test mailboxes and disposable applications. Check that an unconfirmed
request, a different Reply-To address and a reply confirming a different ID
never authorize deletion. Confirm one of two applications sharing an address and
verify that only its credentials stop working. Reuse its name with a new client
ID and check that replaying the old receipt leaves the new client intact.
