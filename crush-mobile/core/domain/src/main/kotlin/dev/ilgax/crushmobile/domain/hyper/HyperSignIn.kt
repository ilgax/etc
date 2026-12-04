package dev.ilgax.crushmobile.domain.hyper

import dev.ilgax.crushmobile.domain.workspace.WorkspaceSession
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import java.io.IOException

/** What the Hyper sign-in sheet shows. */
public sealed interface HyperSignInState {
    public data object Starting : HyperSignInState

    /** Waiting for the user to approve [userCode] at [verificationUrl]; valid until [expiresAtMillis]. */
    public data class Waiting(val userCode: String, val verificationUrl: String, val expiresAtMillis: Long) : HyperSignInState

    /** Signed in; storing the credential on the Crush machine and starting the agent. */
    public data object Saving : HyperSignInState
    public data object Done : HyperSignInState
    public data class Failed(val message: String) : HyperSignInState
}

/**
 * "Use Prism (Charm Hyper)" (D37): the device flow of Crush's `oauth_hyper.go`, then what the
 * TUI does with the result, through the server API: `SetProviderAPIKey(ScopeGlobal, "hyper",
 * token)`, `UpdatePreferredModel(ScopeGlobal, large, hyper/prism)` (and small `prism-flash` when
 * none is set), then agent init. Nothing is written to the Crush machine by any other route.
 */
public class HyperSignIn(
    private val auth: HyperAuthClient,
    private val session: WorkspaceSession,
    private val scope: CoroutineScope,
    private val now: () -> Long = System::currentTimeMillis,
) {
    private val _state = MutableStateFlow<HyperSignInState>(HyperSignInState.Starting)
    public val state: StateFlow<HyperSignInState> = _state.asStateFlow()
    private var job: Job? = null

    public fun start() {
        job?.cancel()
        _state.value = HyperSignInState.Starting
        job = scope.launch {
            try {
                val device = auth.initiate()
                _state.value = HyperSignInState.Waiting(
                    device.userCode, device.verificationUrl, now() + device.expiresIn * 1000L,
                )
                val token = auth.complete(device)
                _state.value = HyperSignInState.Saving
                session.useHyperToken(auth.tokenJson(token))
                _state.value = HyperSignInState.Done
            } catch (e: CancellationException) {
                throw e
            } catch (e: IOException) {
                _state.value = HyperSignInState.Failed(e.message ?: "Sign-in failed")
            }
        }
    }

    public fun cancel() { job?.cancel() }
}
