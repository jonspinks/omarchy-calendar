import QtQuick
import QtTest
import "../../.." as Datebook

// An account whose sign-in lapsed gets a card with a Sign in button that
// names it; offline and failed accounts get Retry instead. Run by tests/run.sh.
Item {
  id: root
  width: 400
  height: 600

  Datebook.AccountAlert {
    id: lapsed; width: 236
    account: ({ name: "Work", status: "signin", lastSync: 1796423773,
                error: "Microsoft refused the saved sign-in (invalid_grant: AADSTS50078: Presented multi-factor authentication has expired)" })
  }
  Datebook.AccountAlert {
    id: offline; y: 250; width: 236
    account: ({ name: "Home", status: "offline", lastSync: 1796423773, error: "timed out" })
  }
  SignalSpy { id: signInSpy; target: lapsed; signalName: "signIn" }
  SignalSpy { id: retrySpy; target: offline; signalName: "retry" }

  function button(item, label) {
    for (var i = 0; i < item.children.length; i++) {
      var c = item.children[i]
      if (c.text === label && c.visible && c.clicked !== undefined) return c
      var found = button(c, label)
      if (found) return found
    }
    return null
  }

  TestCase {
    name: "AccountAlert"
    when: windowShown

    function test_lapsed_sign_in_says_so_and_offers_the_fix() {
      compare(lapsed.headline, "Work needs you to sign in again")
      verify(lapsed.detail.indexOf("multi-factor") >= 0, lapsed.detail)
      verify(lapsed.detail.indexOf("last synced") >= 0, lapsed.detail)
      verify(button(lapsed, "Retry") === null)
      var b = button(lapsed, "Sign in")
      verify(b !== null)
      b.clicked()
      compare(signInSpy.count, 1)
      compare(signInSpy.signalArguments[0][0], "Work")
    }

    function test_offline_offers_retry_not_sign_in() {
      compare(offline.headline, "Home is offline")
      verify(button(offline, "Sign in") === null)
      button(offline, "Retry").clicked()
      compare(retrySpy.count, 1)
    }
  }
}
