package dev.ilgax.crushmobile.domain.connection

import dev.ilgax.crushmobile.transport.SshTransport
import kotlinx.coroutines.delay

/**
 * Makes sure a `crush server` listens on the profile's unix socket (R-A, D28): resolves the
 * socket path on the server, and starts the server there (detached, so it outlives the SSH
 * session and keeps workspaces open when the phone drops off) when no socket is present.
 */
internal class CrushServerLauncher(
    private val transport: SshTransport,
    private val socketPath: String,
    private val crushCommand: String,
    /** Extra `KEY=value` environment for the started server (tests point Crush at scratch dirs). */
    private val env: Map<String, String> = emptyMap(),
    private val startTimeoutMs: Long = 20_000,
    private val progress: (String) -> Unit = {},
) {
    // The login shell of the account may be fish/csh; the scripts here are POSIX sh.
    private suspend fun sh(script: String, timeoutMs: Long = 30_000): ExecResult =
        transport.run("sh -c " + shellQuote(script), timeoutMs)

    /** Absolute socket path on the server. */
    suspend fun resolveSocket(): String {
        val expr = expandable(socketPath, "socket path")
        val r = sh("printf %s $expr")
        if (!r.ok || r.stdout.isBlank()) throw ServerStartException("Cannot resolve the socket path $socketPath: ${r.stderr.trim()}")
        return r.stdout.trim()
    }

    /** True when something is bound to [socket] (not proof that it answers). */
    suspend fun socketExists(socket: String): Boolean = sh("[ -S ${shellQuote(socket)} ]").ok

    /** Starts the server unless [isUp] already finds one; returns once the socket appears. */
    suspend fun ensureStarted(socket: String, lastHealthError: () -> String? = { null }, isUp: suspend () -> Boolean) {
        if (socketExists(socket) && isUp()) return
        progress("Starting Crush on the server")
        val crush = expandable(crushCommand, "crush command")
        val check = sh("$PATH_PREFIX command -v $crush >/dev/null 2>&1")
        if (!check.ok) throw CrushNotInstalledException(crushCommand)
        val r = sh(startScript(socket, crush), timeoutMs = 20_000)
        if (!r.ok) throw ServerStartException(r.stderr.ifBlank { r.stdout }.trim().ifBlank { "start script failed (exit ${r.exit})" })
        val deadline = System.currentTimeMillis() + startTimeoutMs
        while (System.currentTimeMillis() < deadline) {
            if (socketExists(socket) && isUp()) return
            delay(300)
        }
        val log = sh("tail -n 15 ${shellQuote(logFile(socket))} 2>/dev/null").stdout.trim()
        val why = lastHealthError()?.let { "\nLast check: $it" }.orEmpty()
        throw ServerStartException("The server did not come up in ${startTimeoutMs / 1000}s." + why + if (log.isNotEmpty()) "\n\nServer log:\n$log" else "")
    }

    private fun logFile(socket: String) = socket.substringBeforeLast('/', ".") + "/server.log"

    private fun startScript(socket: String, crush: String): String {
        val dir = shellQuote(socket.substringBeforeLast('/', "."))
        val sock = shellQuote(socket)
        val exports = env.entries.joinToString(" ") { "export ${it.key}=${shellQuote(it.value)};" }
        // A leftover socket of a dead server would make the new one fail to bind.
        return "$PATH_PREFIX $exports mkdir -p $dir && rm -f $sock && " +
            "if command -v setsid >/dev/null 2>&1; then S=setsid; else S=; fi; " +
            "nohup \$S $crush server --host unix://$sock >> ${shellQuote(logFile(socket))} 2>&1 < /dev/null & " +
            "sleep 0.2; exit 0"
    }

    companion object {
        // Non-interactive SSH shells rarely have the user's PATH additions.
        const val PATH_PREFIX = "export PATH=\"\$HOME/.local/bin:\$HOME/go/bin:/usr/local/bin:\$PATH\";"

        private val SAFE = Regex("[A-Za-z0-9._/@:+=,-]+")

        /**
         * A double-quoted shell word for [raw] in which a leading `~/` or `$HOME/` expands to the
         * home directory and nothing else can (so a profile cannot inject commands).
         */
        fun expandable(raw: String, what: String): String {
            val s = raw.trim()
            val rest = when {
                s == "~" || s == "\$HOME" -> return "\"\$HOME\""
                s.startsWith("~/") -> s.removePrefix("~/").let { "\"\$HOME/" to it }
                s.startsWith("\$HOME/") -> s.removePrefix("\$HOME/").let { "\"\$HOME/" to it }
                else -> "\"" to s
            }
            require(rest.second.isNotEmpty() && SAFE.matches(rest.second)) { "Unsupported characters in the $what: $raw" }
            return rest.first + rest.second + "\""
        }
    }
}
