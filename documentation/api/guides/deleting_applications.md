# Deleting API applications

People who registered for an API key can ask us to close their application or to
delete their personal data. Both are handled the same way. If the request asks
to delete personal data or mentions GDPR, reply within one month of receiving
it.

1. Check the Openverse inbox every week, including the Spam folder.
2. Check that the request comes from the email address used in the registration.
   If it doesn't, ask the person to write from that address. Don't ask for ID.
3. In Django admin, open "O auth2 registrations" and search for the email
   address or client ID. If the person has other registrations that they didn't
   mention, ask whether to delete those too.
4. Open the registration and select "Delete". This can't be undone.
5. Check that a copy of the confirmation email arrived in the Openverse inbox.
   It is our record of the deletion. If admin says that the email wasn't sent,
   reply to the request yourself.

Forward requests about WordPress.org accounts, legal complaints, and requests
that you think we should refuse to `dpo@wordpress.org`.

## After restoring a database backup

Restoring a backup brings deleted registrations back. Find the confirmation
emails sent since the backup was made, and delete those registrations again.
