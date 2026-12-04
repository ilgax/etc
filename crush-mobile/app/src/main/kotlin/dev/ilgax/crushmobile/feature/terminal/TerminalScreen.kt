package dev.ilgax.crushmobile.feature.terminal

import androidx.compose.runtime.Composable
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Settings
import dev.ilgax.crushmobile.domain.profile.ConnectionProfile
import dev.ilgax.crushmobile.ui.components.EmptyState

/**
 * Terminal tab (D19). The Termux terminal libraries could not be adopted yet (see the phase-1
 * report), so this is a placeholder until that decision is made.
 */
@Composable
fun TerminalScreen(profile: ConnectionProfile) {
    EmptyState(
        Icons.Filled.Settings, "Terminal is not available yet",
        "The terminal for ${profile.name} needs the Termux terminal libraries, which are not wired in yet.",
    )
}
