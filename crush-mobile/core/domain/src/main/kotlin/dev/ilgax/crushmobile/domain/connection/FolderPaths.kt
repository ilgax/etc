package dev.ilgax.crushmobile.domain.connection

/** Home-relative folder paths (`~`, `~/x`) and the shell snippet that turns them into absolute ones. */
public object FolderPaths {
    public fun isHomeRelative(path: String): Boolean = path == "~" || path.startsWith("~/")

    /**
     * POSIX sh that prints the absolute form of the home-relative [path] (no newline). With [create]
     * the folder is made first (`mkdir -p`). The path is quoted, so it may contain anything.
     */
    public fun script(path: String, create: Boolean): String {
        require(isHomeRelative(path)) { "not a home-relative path: $path" }
        val rest = path.removePrefix("~").trimEnd('/')
        val target = "\"\$HOME\"" + if (rest.isEmpty()) "" else shellQuote(rest)
        return "p=$target; " + (if (create) "mkdir -p \"\$p\" && " else "") + "printf %s \"\$p\""
    }
}
