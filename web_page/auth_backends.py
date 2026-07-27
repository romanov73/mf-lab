from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import BaseBackend
from ldap3 import Connection, Server
from ldap3.core.exceptions import LDAPException
from ldap3.utils.conv import escape_filter_chars

from web_page.models import UniGroup


@dataclass
class ExternalUserProfile:
    username: str
    full_name: str = "Unknown"
    email: str = ""
    group_name: str | None = None
    is_teacher: bool = False


class InstitutionAuthBackend(BaseBackend):
    """
    Authentication backend prepared for the university identity provider.

    It is disabled by default. When the university provides LDAP/SSO details,
    enable it through settings instead of changing login views.
    """

    def authenticate(self, request, username: str | None = None, password: str | None = None, **kwargs):
        if not getattr(settings, "INSTITUTION_AUTH_ENABLED", False):
            return None

        if not username or not password:
            return None

        auth_type = getattr(settings, "INSTITUTION_AUTH_TYPE", "ldap")
        if auth_type != "ldap":
            return None

        profile = self._authenticate_ldap(username.strip(), password)
        if profile is None:
            return None

        return self._sync_user(profile, password=password)

    def get_user(self, user_id):
        User = get_user_model()
        try:
            return User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return None

    def _authenticate_ldap(self, username: str, password: str) -> ExternalUserProfile | None:
        ldap_url = getattr(settings, "INSTITUTION_LDAP_URL", "")
        bind_dn = getattr(settings, "INSTITUTION_LDAP_BIND_DN", "")
        bind_password = getattr(settings, "INSTITUTION_LDAP_BIND_PASSWORD", "")
        user_dn_template = getattr(settings, "INSTITUTION_LDAP_USER_DN_TEMPLATE", "")

        if not ldap_url:
            return None

        try:
            server = self._ldap_server(ldap_url)
            if bind_dn and bind_password:
                return self._authenticate_ldap_with_service_bind(server, username, password, bind_dn, bind_password)

            if user_dn_template:
                user_dn = user_dn_template.format(username=username)
                with self._bound_connection(server, user_dn, password) as conn:
                    profile = self._load_ldap_profile(conn, username)
                    return profile or ExternalUserProfile(username=username)
        except LDAPException as exc:
            print(f"LDAP authentication failed: {exc}")
            return None

        return None

    def _ldap_server(self, ldap_url: str) -> Server:
        parsed_url = urlparse(ldap_url)
        if parsed_url.scheme in ("ldap", "ldaps") and parsed_url.hostname:
            return Server(
                parsed_url.hostname,
                port=parsed_url.port or (636 if parsed_url.scheme == "ldaps" else 389),
                use_ssl=parsed_url.scheme == "ldaps",
                get_info=None,
            )

        return Server(ldap_url, get_info=None)

    def _authenticate_ldap_with_service_bind(
        self,
        server: Server,
        username: str,
        password: str,
        bind_dn: str,
        bind_password: str,
    ) -> ExternalUserProfile | None:
        with self._bound_connection(server, bind_dn, bind_password) as service_conn:
            entry = self._find_ldap_user_entry(service_conn, username)
            if entry is None:
                return None

            user_dn = entry.entry_dn
            profile = self._profile_from_entry(username, entry)

        with self._bound_connection(server, user_dn, password):
            return profile

    def _bound_connection(self, server: Server, user: str, password: str) -> Connection:
        if getattr(settings, "INSTITUTION_LDAP_START_TLS", False):
            conn = Connection(server, user=user, password=password, auto_bind=False)
            conn.open()
            conn.start_tls()
            conn.bind()
            return conn

        conn = Connection(server, user=user, password=password, auto_bind=True)
        return conn

    def _find_ldap_user_entry(self, conn: Connection, username: str):
        search_base = getattr(settings, "INSTITUTION_LDAP_SEARCH_BASE", "")
        username_attr = getattr(settings, "INSTITUTION_LDAP_USERNAME_ATTR", "uid")
        full_name_attr = getattr(settings, "INSTITUTION_LDAP_FULL_NAME_ATTR", "cn")
        email_attr = getattr(settings, "INSTITUTION_LDAP_EMAIL_ATTR", "mail")
        group_attr = getattr(settings, "INSTITUTION_LDAP_GROUP_ATTR", "")

        if not search_base:
            return None

        attributes = [full_name_attr, email_attr]
        if group_attr:
            attributes.append(group_attr)

        if conn.search(search_base=search_base, search_filter=self._ldap_search_filter(username), attributes=attributes):
            return conn.entries[0]

        return None

    def _ldap_search_filter(self, username: str) -> str:
        username_attr = getattr(settings, "INSTITUTION_LDAP_USERNAME_ATTR", "uid")
        additional_filter = getattr(settings, "INSTITUTION_LDAP_SEARCH_FILTER_ADDITIONAL", "").strip()
        username_filter = f"({username_attr}={escape_filter_chars(username)})"

        if additional_filter:
            return f"(&{username_filter}{additional_filter})"

        return username_filter

    def _load_ldap_profile(self, conn: Connection, username: str) -> ExternalUserProfile | None:
        entry = self._find_ldap_user_entry(conn, username)
        if entry is None:
            return ExternalUserProfile(username=username)

        return self._profile_from_entry(username, entry)

    def _profile_from_entry(self, username: str, entry) -> ExternalUserProfile:
        full_name_attr = getattr(settings, "INSTITUTION_LDAP_FULL_NAME_ATTR", "cn")
        email_attr = getattr(settings, "INSTITUTION_LDAP_EMAIL_ATTR", "mail")
        group_attr = getattr(settings, "INSTITUTION_LDAP_GROUP_ATTR", "")
        teacher_group_value = getattr(settings, "INSTITUTION_LDAP_TEACHER_GROUP_VALUE", "")

        full_name = str(getattr(entry, full_name_attr, "") or "Unknown")
        email = str(getattr(entry, email_attr, "") or "") if email_attr else ""
        group_name = str(getattr(entry, group_attr, "") or "") if group_attr else ""
        is_teacher = bool(teacher_group_value and group_name == teacher_group_value)

        return ExternalUserProfile(
            username=username,
            full_name=full_name or "Unknown",
            email=email,
            group_name=group_name or None,
            is_teacher=is_teacher,
        )

    def _legacy_load_ldap_profile(self, conn: Connection, username: str) -> ExternalUserProfile | None:
        search_base = getattr(settings, "INSTITUTION_LDAP_SEARCH_BASE", "")
        username_attr = getattr(settings, "INSTITUTION_LDAP_USERNAME_ATTR", "uid")
        full_name_attr = getattr(settings, "INSTITUTION_LDAP_FULL_NAME_ATTR", "cn")
        group_attr = getattr(settings, "INSTITUTION_LDAP_GROUP_ATTR", "")
        teacher_group_value = getattr(settings, "INSTITUTION_LDAP_TEACHER_GROUP_VALUE", "")

        if not search_base:
            return ExternalUserProfile(username=username)

        search_filter = f"({username_attr}={username})"
        attributes = [full_name_attr]
        if group_attr:
            attributes.append(group_attr)

        if not conn.search(search_base=search_base, search_filter=search_filter, attributes=attributes):
            return ExternalUserProfile(username=username)

        entry = conn.entries[0]
        full_name = str(getattr(entry, full_name_attr, "") or "Unknown")
        group_name = str(getattr(entry, group_attr, "") or "") if group_attr else ""
        is_teacher = bool(teacher_group_value and group_name == teacher_group_value)

        return ExternalUserProfile(
            username=username,
            full_name=full_name or "Unknown",
            group_name=group_name or None,
            is_teacher=is_teacher,
        )

    def _sync_user(self, profile: ExternalUserProfile, password: str | None = None):
        User = get_user_model()
        user, _created = User.objects.get_or_create(username=profile.username)

        user.full_name = profile.full_name or user.full_name or "Unknown"
        user.email = profile.email or user.email
        user.is_teacher = profile.is_teacher

        if profile.group_name and not profile.is_teacher:
            group, _ = UniGroup.objects.get_or_create(name=profile.group_name)
            user.uni_group = group

        if profile.is_teacher:
            user.uni_group = None

        if password and getattr(settings, "INSTITUTION_LDAP_SAVE_LOGIN_PASSWORD", False):
            user.set_password(password)
        else:
            user.set_unusable_password()

        user.save()
        return user
