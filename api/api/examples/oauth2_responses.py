auth_register_201_example = {
    "name": "My amazing project",
    "client_id": "<Openverse API client ID>",
    "client_secret": "<Openverse API client secret>",
}


auth_request_deletion_202_example = {
    "msg": "If this address has applications, we will email you links to delete them.",
}


auth_token_200_example = {
    "access_token": "<Openverse API token>",
    "scope": "read write groups",
    "expires_in": 36000,
    "token_type": "Bearer",
}


auth_key_info_200_example = {
    "requests_this_minute": 2,
    "requests_today": 40,
    "rate_limit_model": "enhanced",
}
