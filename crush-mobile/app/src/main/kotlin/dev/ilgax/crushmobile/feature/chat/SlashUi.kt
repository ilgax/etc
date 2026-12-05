package dev.ilgax.crushmobile.feature.chat

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import dev.ilgax.crushmobile.api.model.MCPPrompt
import dev.ilgax.crushmobile.api.model.SkillInfo
import dev.ilgax.crushmobile.domain.chat.BuiltinCommand
import dev.ilgax.crushmobile.domain.chat.PendingAttachment
import dev.ilgax.crushmobile.domain.chat.SlashCommand

/** What the composer's `/` list needs from the screen (D54): the list, the palette actions, and the two reads. */
internal class SlashHost(
    val load: suspend () -> List<SlashCommand>,
    val run: (BuiltinCommand) -> Unit,
    val skill: suspend (SkillInfo, Long) -> PendingAttachment,
    val mcpText: suspend (MCPPrompt, Map<String, String>) -> String,
)

/** The command list above the message box while the box holds `/` and a filter. [items] null means still loading. */
@Composable
internal fun SlashList(items: List<SlashCommand>?, onPick: (SlashCommand) -> Unit) {
    Surface(
        Modifier.fillMaxWidth().padding(bottom = 8.dp).heightIn(max = 280.dp), shape = RoundedCornerShape(16.dp),
        color = MaterialTheme.colorScheme.surfaceContainerHigh,
    ) {
        when {
            items == null -> Text("Loading commands…", Modifier.padding(16.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
            items.isEmpty() -> Text("No commands match", Modifier.padding(16.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
            else -> LazyColumn {
                items(items, key = { it.key() }) { c ->
                    Row(
                        Modifier.fillMaxWidth().clickable { onPick(c) }.heightIn(min = 52.dp).padding(horizontal = 16.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(c.title, style = MaterialTheme.typography.bodyLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            c.subtitle?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis) }
                        }
                        when (c) {
                            is SlashCommand.Skill -> Text("Skill", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.outline)
                            is SlashCommand.Mcp -> Text("MCP", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.outline)
                            is SlashCommand.Builtin -> {}
                        }
                    }
                    HorizontalDivider()
                }
            }
        }
    }
}

private fun SlashCommand.key(): String = when (this) {
    is SlashCommand.Builtin -> "b:${kind.name}"
    is SlashCommand.Skill -> "s:${info.id}"
    is SlashCommand.Mcp -> "m:${prompt.id}"
}

/** The argument form of an MCP prompt (`dialog/arguments.go`): one field per argument, required ones marked. */
@Composable
internal fun McpArgumentsDialog(prompt: MCPPrompt, onRun: (Map<String, String>) -> Unit, onWarn: (String) -> Unit, onDismiss: () -> Unit) {
    val values = remember { mutableStateMapOf<String, String>() }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(prompt.title?.takeIf { it.isNotBlank() } ?: "MCP Prompt Arguments") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                prompt.description?.takeIf { it.isNotBlank() }?.let { Text(it, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                prompt.arguments.forEach { a ->
                    OutlinedTextField(
                        values[a.id].orEmpty(), { values[a.id] = it }, Modifier.fillMaxWidth().widthIn(min = 200.dp),
                        label = { Text(a.title.ifBlank { a.id } + if (a.required == true) " *" else "") },
                        supportingText = a.description?.takeIf { it.isNotBlank() }?.let { { Text(it) } },
                    )
                }
            }
        },
        confirmButton = {
            TextButton({
                val missing = prompt.arguments.firstOrNull { it.required == true && values[it.id].isNullOrBlank() }
                if (missing != null) onWarn("Required argument '${missing.title.ifBlank { missing.id }}' is missing.")
                else onRun(prompt.arguments.associate { it.id to values[it.id].orEmpty() })
            }, Modifier.heightIn(min = 48.dp)) { Text("Run") }
        },
        dismissButton = { TextButton(onDismiss, Modifier.heightIn(min = 48.dp)) { Text("Cancel") } },
    )
}
