# Deleting API applications

People who registered for an API key can ask us to close their application or to
delete their personal data. Handle both the same way: once an application is
closed, we have no reason to keep its owner's email address.

Reply to requests about personal data or GDPR within one month of receiving
them, because the law requires it. Other requests have no legal deadline.

## Self-service deletion

People can delete their applications themselves, so reply to a request with
these instructions first:

- To delete one application, send a `DELETE` request to
  `https://api.openverse.org/v1/auth_tokens/application/` with its access token.
- To delete applications without their credentials, send the registered email
  address to `https://api.openverse.org/v1/auth_tokens/delete/`:

  ```bash
  curl -X POST https://api.openverse.org/v1/auth_tokens/delete/ \
    -H "Content-Type: application/json" \
    -d '{"email": "user@example.com"}'
  ```

  We email a link for each application to that address. The links work for 24
  hours.

If the person can't do this or prefers that we do it, delete the application in
Django admin. The time limit still counts from their first message.

## Deleting an application in Django admin

1. Check the Openverse inbox every week, including the Spam folder. A request
   counts as received even if it was marked as spam.
2. In Django admin, open "O auth2 registrations" and search for the client ID or
   email address. If the person has other registrations that they didn't
   mention, ask whether to delete those too.
3. Check that the request came from the registered email address. That is enough
   proof in most cases, so don't ask for an identity document: it would give us
   more personal data to protect. If something looks wrong,
   [ask for confirmation](#when-to-ask-for-confirmation) first.
4. Open the registration, check the client ID and select "Delete". This also
   deletes the application and its access tokens, and can't be undone. If there
   is no "Delete" button, ask a developer. Admin hides it for the applications
   that Openverse itself uses, and when it can't tell which application belongs
   to the registration. It also hides it if your account doesn't have permission
   to delete both registrations and throttled applications.
5. Check that a copy of the confirmation email arrived in the Openverse inbox,
   and keep it. It is our proof of the deletion. If admin says that an email
   wasn't sent, send it yourself.

Forward requests about WordPress.org accounts, legal complaints, and requests
that you think we should refuse to `dpo@wordpress.org`. Openverse can't delete
WordPress.org accounts, and refusing a request is a legal decision.

## When to ask for confirmation

Ask for confirmation if:

- the request came from a different address than the registered one
- replies would go to a different address than the sender's
- it isn't clear which application the person means

Send a new email to the registered address, list the client IDs, and ask the
owner to confirm. Don't reply to the original message, because the reply could
go to someone who is pretending to be the owner.

We don't do this for every request. It delays genuine ones, and the owner finds
out about a wrong deletion from the confirmation email and can register again.

If nobody replies within a week, send a reminder. Don't delete anything without
a reply. If the request is about personal data, ask `dpo@wordpress.org` what to
do before the month is over.

## After restoring a database backup

Restoring a backup brings deleted registrations back. Find the confirmation
emails sent since the backup was made, and delete those registrations again
before reopening the API, so that the deleted credentials don't work.

Match them by client ID, not by name. Names can be reused after a deletion, so a
registration with the same name can be a new one that we should keep.
