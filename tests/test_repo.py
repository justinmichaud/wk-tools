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

    def test_any_other_host_is_refused_whatever_the_form_since_wk_holds_a_login_for_github_alone(self):
        for typed, host in (("git@gitlab.example.org:group/sub/name.git", "gitlab.example.org"), ("ssh://codeberg.org/owner/name", "codeberg.org"),
                            ("git@git.sr.ht:~owner/name", "git.sr.ht"), ("https://example.org/a/b", "example.org"),
                            ("ssh://git@example.org:2222/owner/name.git", "example.org")):
            self.assertEqual(self.refused(typed), "%s is on %s, and wk holds a login for GitHub alone: a repository on another host cannot "
                                                  "be a workspace" % (typed, host))

    def test_an_https_address_is_refused_with_the_ssh_one_to_type(self):
        self.assertEqual(self.refused("https://github.com/justinmichaud/jspi-tests.git"),
                         "https://github.com/justinmichaud/jspi-tests.git is an HTTPS address, and a repository is named by its ssh "
                         "one: git@github.com:justinmichaud/jspi-tests.git")
        self.assertIn("git@github.com:a/b", self.refused("http://github.com/a/b"))

    def test_a_port_is_refused_since_https_has_another(self):
        for typed in ("ssh://git@github.com:2222/owner/name.git", "ssh://git@github.com:owner/name.git"):
            self.assertIn("names a port", self.refused(typed), typed)

    def test_a_word_that_is_no_ssh_address_is_refused_with_the_two_forms(self):
        for typed in ("justinmichaud/jspi-tests", "jspi-tests", "github.com:owner/name.git", "git@github.com:/abs/path", "/srv/git/name.git",
                      "file:///srv/git/name.git", "git://github.com/owner/name.git", "ssh://github.com", "git@github.com:", ""):
            self.assertEqual(self.refused(typed), "%s does not name a repository: its ssh address does, git@<host>:<owner>/<name>.git or "
                                                  "ssh://git@<host>/<owner>/<name>.git" % typed, typed)
