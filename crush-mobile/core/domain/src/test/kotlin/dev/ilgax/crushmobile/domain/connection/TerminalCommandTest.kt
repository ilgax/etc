package dev.ilgax.crushmobile.domain.connection

import dev.ilgax.crushmobile.domain.profile.ConnectionProfile
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.Assertions.assertTrue

class TerminalCommandTest {
    private val p = ConnectionProfile("id", "n", host = "h", user = "u", crushCommand = "~/.crush-mobile/bin/crush")

    @Test fun runsCrushInTheWorkspace() {
        val c = TerminalCommand.build(p, "/home/u/my proj")
        assertTrue("cd '/home/u/my proj' && exec \"\$HOME/.crush-mobile/bin/crush\"" in c, c)
        assertTrue("TERM=xterm-256color" in c)
    }

    @Test fun quotesHostilePaths() {
        val c = TerminalCommand.build(p, "/x'; rm -rf /; '")
        assertTrue("cd '/x'\\''; rm -rf /; '\\'''" in c, c)
    }

    @Test fun fallsBackToLoginShell() {
        assertTrue("-l" in TerminalCommand.build(p, null))
    }
}
