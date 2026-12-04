package dev.ilgax.crushmobile.transport

import org.junit.jupiter.api.Assumptions
import java.io.Closeable
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.net.Socket
import java.nio.file.Files
import java.nio.file.Path
import java.util.concurrent.TimeUnit

/**
 * Starts a throw-away OpenSSH server on 127.0.0.1 with key-only auth and a
 * freshly generated client key. Skips the calling test (via JUnit assumptions)
 * when sshd / ssh-keygen are not available.
 */
class SshdHarness private constructor(private val dir: Path, val port: Int, private var process: Process) : Closeable {
    val clientKey: Path = dir.resolve("client_ed25519")
    val hostPublicKey: String get() = Files.readString(dir.resolve("host_ed25519.pub")).trim()
    val user: String = System.getProperty("user.name") ?: "root"

    /** Known-hosts line for the generated host key. */
    val knownHostsLine: String
        get() = "[127.0.0.1]:$port " + hostPublicKey.split(" ").take(2).joinToString(" ")

    fun config(remoteSocketPath: String = "/nonexistent") = SshConfig(
        host = "127.0.0.1", port = port, user = user, remoteSocketPath = remoteSocketPath,
        connectTimeoutMs = 10_000, keepAliveIntervalMs = 2_000, keepAliveMaxMissed = 2,
    )

    fun identity(): SshIdentity = FileKeyIdentity(clientKey)

    /** Stops sshd, generates a new host key and starts sshd again on the same port. */
    fun restartWithNewHostKey() {
        stop()
        Files.delete(dir.resolve("host_ed25519")); Files.delete(dir.resolve("host_ed25519.pub"))
        run(dir, "ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", dir.resolve("host_ed25519").toString())
        process = launch(dir, port)
        waitListening(process, dir, port)
    }

    private fun stop() {
        process.destroy()
        if (!process.waitFor(5, TimeUnit.SECONDS)) process.destroyForcibly()
    }

    override fun close() {
        process.destroy()
        if (!process.waitFor(5, TimeUnit.SECONDS)) process.destroyForcibly()
        dir.toFile().deleteRecursively()
    }

    companion object {
        const val SSHD = "/usr/sbin/sshd"

        fun startOrSkip(): SshdHarness {
            Assumptions.assumeTrue(Files.isExecutable(Path.of(SSHD)), "sshd not installed")
            // sshd refuses to start without its privilege-separation directory.
            val privsep = Path.of("/run/sshd")
            if (!Files.isDirectory(privsep)) try { Files.createDirectories(privsep) } catch (_: Exception) { }
            Assumptions.assumeTrue(Files.isDirectory(privsep), "/run/sshd missing and not creatable")

            val dir = Files.createTempDirectory("sshd-test")
            run(dir, "ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", dir.resolve("host_ed25519").toString())
            run(dir, "ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", dir.resolve("client_ed25519").toString())
            Files.copy(dir.resolve("client_ed25519.pub"), dir.resolve("authorized_keys"))
            val port = ServerSocket(0).use { it.localPort }
            val cfg = dir.resolve("sshd_config")
            Files.writeString(
                cfg,
                """
                Port $port
                ListenAddress 127.0.0.1
                HostKey ${dir.resolve("host_ed25519")}
                PidFile ${dir.resolve("sshd.pid")}
                AuthorizedKeysFile ${dir.resolve("authorized_keys")}
                PasswordAuthentication no
                KbdInteractiveAuthentication no
                PubkeyAuthentication yes
                AllowStreamLocalForwarding yes
                StrictModes no
                PermitRootLogin prohibit-password
                UsePAM no
                LogLevel ERROR
                """.trimIndent() + "\n",
            )
            val p = launch(dir, port)
            waitListening(p, dir, port)
            return SshdHarness(dir, port, p)
        }

        private fun launch(dir: Path, port: Int): Process =
            ProcessBuilder(SSHD, "-D", "-e", "-f", dir.resolve("sshd_config").toString(), "-p", port.toString())
                .redirectErrorStream(true)
                .redirectOutput(dir.resolve("sshd.log").toFile())
                .start()

        private fun waitListening(p: Process, dir: Path, port: Int) {
            val deadline = System.currentTimeMillis() + 10_000
            while (System.currentTimeMillis() < deadline) {
                if (!p.isAlive) {
                    val log = runCatching { Files.readString(dir.resolve("sshd.log")) }.getOrDefault("")
                    dir.toFile().deleteRecursively()
                    skip("sshd exited: $log")
                }
                try {
                    Socket().use { it.connect(InetSocketAddress("127.0.0.1", port), 200) }
                    return
                } catch (_: Exception) {
                    Thread.sleep(50)
                }
            }
            p.destroyForcibly()
            skip("sshd did not start listening")
        }

        private fun skip(msg: String): Nothing = throw org.opentest4j.TestAbortedException(msg)

        private fun run(dir: Path, vararg cmd: String) {
            val p = ProcessBuilder(*cmd).directory(dir.toFile()).redirectErrorStream(true).start()
            val out = p.inputStream.readBytes().decodeToString()
            check(p.waitFor() == 0) { "${cmd.joinToString(" ")} failed: $out" }
        }
    }
}
