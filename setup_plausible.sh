#!/bin/bash
set -e
PLAUSIBLE_SERVICE_NAME="${PLAUSIBLE_SERVICE_NAME:-plausible}"

# Plausible Community Edition has no Sites API, so the user, its team, the
# "localhost" site and its goals are all created through `rpc`.
custom_events=$(node ./frontend/bin/get-custom-event-names.js)

echo "Setting up the localhost site and its custom events:"
echo "$custom_events"

docker compose exec -T "$PLAUSIBLE_SERVICE_NAME" \
  /app/bin/plausible rpc "
user =
  Plausible.Repo.get_by(Plausible.Auth.User, email: \"deploy@example.com\") ||
    Plausible.Repo.insert!(
      Plausible.Auth.User.new(%{
        name: \"Deploy\",
        email: \"deploy@example.com\",
        password: \"openverse-plausible\",
        password_confirmation: \"openverse-plausible\"
      })
    )

{:ok, _team} = Plausible.Teams.get_or_create(user)

site =
  case Plausible.Sites.get_by_domain(\"localhost\") do
    nil ->
      {:ok, %{site: site}} =
        Plausible.Sites.create(user, %{\"domain\" => \"localhost\", \"timezone\" => \"UTC\"})

      IO.puts(\"Domain created.\")
      site

    site ->
      IO.puts(\"Domain already exists.\")
      site
  end

for event_name <- ~w($custom_events) do
  {:ok, _goal} = Plausible.Goals.find_or_create(site, %{\"goal_type\" => \"event\", \"event_name\" => event_name})
end

IO.puts(\"Custom events verified.\")
"
