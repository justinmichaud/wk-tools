import unittest

from wk.core.errors import Refused
from wk.workspace import repo


class TestOrigin(unittest.TestCase):
    def refused(self, typed):
        with self.assertRaises(Refused) as caught:
            repo.origin(typed)
        return str(caught.exception)

    def test_an_ssh_address_of_either_form_on_github_is_the_same_host_and_path_over_https(self):
        for typed, want in (("git@github.com:justinmichaud/jspi-tests.git", "https://github.com/justinmichaud/jspi-tests.git"),
                            ("ssh://git@github.com/justinmichaud/jspi-tests.git", "https://github.com/justinmichaud/jspi-tests.git"),
                            ("git@GitHub.com:WebKit/WebKit.git", "https://github.com/WebKit/WebKit.git"),
                            ("ssh://github.com/owner/name", "https://github.com/owner/name")):
            self.assertEqual(repo.origin(typed), want, typed)

    def test_a_host_wk_holds_no_login_for_is_refused_whatever_the_form(self):
        for typed, host in (("git@gitlab.example.org:group/sub/name.git", "gitlab.example.org"), ("ssh://codeberg.org/owner/name", "codeberg.org"),
                            ("git@git.sr.ht:~owner/name", "git.sr.ht"), ("https://example.org/a/b", "example.org"),
                            ("ssh://git@example.org:2222/owner/name.git", "example.org")):
            self.assertEqual(self.refused(typed), "%s is on %s, and wk holds a login for GitHub and Igalia GitLab alone: a repository on another host cannot "
                                                  "be a workspace" % (typed, host))

    def test_an_https_address_is_refused_with_the_ssh_one_to_type(self):
        self.assertEqual(self.refused("https://github.com/justinmichaud/jspi-tests.git"),
                         "https://github.com/justinmichaud/jspi-tests.git is an HTTPS address, and a repository is named by its ssh "
                         "one: git@github.com:justinmichaud/jspi-tests.git")
        self.assertIn("git@github.com:a/b", self.refused("http://github.com/a/b"))

    def test_a_port_that_is_not_the_hosts_ssh_port_is_refused_with_the_address_that_is(self):
        for typed in ("ssh://git@github.com:2222/owner/name.git", "ssh://git@github.com:22/owner/name.git"):
            self.assertEqual(self.refused(typed), "%s is not the ssh address of a repository on GitHub, whose ssh is on ssh's own port: "
                                                  "git@github.com:owner/name.git" % typed)

    def test_a_host_whose_ssh_is_on_a_port_of_its_own_is_named_with_it_and_its_origin_has_none(self):
        self.assertEqual(repo.origin("ssh://git@gitlab.igalia.com:4429/jmichaud/comcast-2026-jsc.git"), "https://gitlab.igalia.com/jmichaud/comcast-2026-jsc.git")
        self.assertEqual(repo.origin("ssh://git@GitLab.Igalia.com:4429/group/sub/name.git"), "https://gitlab.igalia.com/group/sub/name.git")
        want = "ssh://git@gitlab.igalia.com:4429/a/b.git"
        for typed in ("git@gitlab.igalia.com:a/b.git", "ssh://git@gitlab.igalia.com/a/b.git", "ssh://git@gitlab.igalia.com:22/a/b.git"):
            self.assertEqual(self.refused(typed), "%s is not the ssh address of a repository on Igalia GitLab, whose ssh is on port 4429: %s" % (typed, want))
        self.assertEqual(self.refused("https://gitlab.igalia.com/a/b.git"), "https://gitlab.igalia.com/a/b.git is an HTTPS address, and a repository "
                                                                            "is named by its ssh one: " + want)

    def test_the_host_an_origin_is_on_is_the_entry_whose_login_it_goes_with(self):
        self.assertEqual([getattr(repo.hosted(address), "name", None) for address in (
            "https://github.com/WebKit/WebKit.git", "https://gitlab.igalia.com/a/b.git", "https://github.com.example.org/a/b.git", "", None)],
            ["GitHub", "Igalia GitLab", None, None, None])

    def test_a_word_that_is_no_ssh_address_is_refused_with_the_two_forms(self):
        for typed in ("justinmichaud/jspi-tests", "jspi-tests", "github.com:owner/name.git", "git@github.com:/abs/path", "/srv/git/name.git",
                      "file:///srv/git/name.git", "git://github.com/owner/name.git", "ssh://github.com", "git@github.com:", "",
                      "ssh://git@github.com:owner/name.git"):
            self.assertEqual(self.refused(typed), "%s does not name a repository: its ssh address does, git@<host>:<owner>/<name>.git or "
                                                  "ssh://git@<host>/<owner>/<name>.git" % typed, typed)
