package dev.ilgax.crushmobile.domain.connection

import dev.ilgax.crushmobile.domain.profile.ConnectionProfile
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import org.junit.jupiter.api.io.TempDir
import java.nio.file.Files
import java.nio.file.Path

class FolderPathsTest {
    @TempDir lateinit var home: Path

    private fun run(path: String, create: Boolean): Pair<Int, String> {
        val p = ProcessBuilder("sh", "-c", FolderPaths.script(path, create)).also { it.environment()["HOME"] = home.toString() }.start()
        val out = p.inputStream.bufferedReader().readText()
        return p.waitFor() to out
    }

    @Test fun `home-relative forms are recognised`() {
        assertTrue(FolderPaths.isHomeRelative("~") && FolderPaths.isHomeRelative("~/projects"))
        assertFalse(FolderPaths.isHomeRelative("/abs") || FolderPaths.isHomeRelative("~user/x") || FolderPaths.isHomeRelative("rel"))
        assertThrows<IllegalArgumentException> { FolderPaths.script("/abs", false) }
    }

    @Test fun `tilde expands to the home directory without creating anything`() {
        assertEquals(0 to home.toString(), run("~", create = true))
        assertEquals(0 to home.toString(), run("~/", create = false))
    }

    @Test fun `a missing folder is created only when asked to`() {
        assertEquals(0 to "$home/projects", run("~/projects", create = false))
        assertFalse(Files.exists(home.resolve("projects")))
        assertEquals(0 to "$home/projects", run("~/projects", create = true))
        assertTrue(Files.isDirectory(home.resolve("projects")))
    }

    @Test fun `odd names are quoted`() {
        val r = run("~/my proj/it's \$x", create = true)
        assertEquals(0, r.first)
        assertTrue(Files.isDirectory(home.resolve("my proj/it's \$x")))
    }

    @Test fun `defaults depend on the profile kind`() {
        assertEquals("~/projects", ConnectionProfile.termux().defaultFolder)
        assertEquals("~", ConnectionProfile("i", "n", host = "h", user = "u").defaultFolder)
    }
}
