package com.unigrab.app.ui.screens.settings

import android.content.Intent
import android.os.Environment
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DarkMode
import androidx.compose.material.icons.filled.FolderOpen
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Language
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Save
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Speed
import androidx.compose.material.icons.filled.Storage
import androidx.compose.material.icons.filled.Terminal
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.unigrab.app.ui.components.AuraBackground
import com.unigrab.app.ui.components.GlassCard
import com.unigrab.app.ui.components.GlassDropdown
import com.unigrab.app.ui.components.GradientButton
import com.unigrab.app.ui.theme.ThemeMode

@Composable
fun SettingsScreen(
    viewModel: SettingsViewModel,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val isUpdating by viewModel.isUpdating.collectAsState()
    val updateStatus by viewModel.updateStatus.collectAsState()
    val ytDlpVersion by viewModel.ytDlpVersion.collectAsState()
    val themeMode by viewModel.themeMode.collectAsState()
    val maxConcurrent by viewModel.maxConcurrentDownloads.collectAsState()

    val folderPickerLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocumentTree()
    ) { uri ->
        if (uri != null) {
            try {
                context.contentResolver.takePersistableUriPermission(
                    uri,
                    Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                )
            } catch (_: Exception) {}
            viewModel.updateDownloadDirectoryFromTreeUri(context, uri)
        }
    }

    val savedDownloadDirectory by viewModel.downloadDirectory.collectAsState()
    val savedCookiesPath by viewModel.cookiesPath.collectAsState()
    val savedProxyUrl by viewModel.proxyUrl.collectAsState()
    val savedDefaultAudioFormat by viewModel.defaultAudioFormat.collectAsState()
    val savedDefaultAudioQuality by viewModel.defaultAudioQuality.collectAsState()
    val savedDefaultVideoFormat by viewModel.defaultVideoFormat.collectAsState()
    val savedDefaultVideoQuality by viewModel.defaultVideoQuality.collectAsState()

    var downloadDirectory by remember { mutableStateOf("") }
    var cookiesPath by remember { mutableStateOf("") }
    var proxyUrl by remember { mutableStateOf("") }
    var defaultAudioFormat by remember { mutableStateOf("bestaudio") }
    var defaultAudioQuality by remember { mutableStateOf("best") }
    var defaultVideoFormat by remember { mutableStateOf("bestvideo+bestaudio/best") }
    var defaultVideoQuality by remember { mutableStateOf("best") }

    val audioFormats = listOf(
        "bestaudio" to "Best Audio (Default)",
        "aac" to "AAC",
        "mp3" to "MP3",
        "m4a" to "M4A",
        "opus" to "Opus"
    )

    val audioQualities = listOf(
        "best" to "Best Quality (Default)",
        "320k" to "320 kbps (High)",
        "256k" to "256 kbps",
        "192k" to "192 kbps (Medium)",
        "128k" to "128 kbps (Low)"
    )

    val videoFormats = listOf(
        "bestvideo+bestaudio/best" to "Best Video + Best Audio (Default)",
        "mp4" to "MP4 Container",
        "webm" to "WebM Container",
        "mkv" to "MKV Container"
    )

    val videoQualities = listOf(
        "best" to "Best Quality (Default)",
        "1080p" to "1080p Max",
        "720p" to "720p Max",
        "480p" to "480p Max",
        "360p" to "360p Max"
    )

    val scrollState = rememberScrollState()

    LaunchedEffect(Unit) {
        viewModel.loadYtDlpVersion(context)
        viewModel.loadSettings(context)
    }

    LaunchedEffect(savedDownloadDirectory) { downloadDirectory = savedDownloadDirectory }
    LaunchedEffect(savedCookiesPath) { cookiesPath = savedCookiesPath }
    LaunchedEffect(savedProxyUrl) { proxyUrl = savedProxyUrl }
    LaunchedEffect(savedDefaultAudioFormat) { defaultAudioFormat = savedDefaultAudioFormat }
    LaunchedEffect(savedDefaultAudioQuality) { defaultAudioQuality = savedDefaultAudioQuality }
    LaunchedEffect(savedDefaultVideoFormat) { defaultVideoFormat = savedDefaultVideoFormat }
    LaunchedEffect(savedDefaultVideoQuality) { defaultVideoQuality = savedDefaultVideoQuality }

    val defaultDownloadDir = java.io.File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "UniGrab").absolutePath
    val displayStoragePath = downloadDirectory.ifBlank { defaultDownloadDir }

    AuraBackground(modifier = modifier) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(scrollState)
                .padding(horizontal = 16.dp)
                .padding(bottom = 90.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            Spacer(modifier = Modifier.height(8.dp))

            Text(
                text = "Settings",
                style = MaterialTheme.typography.displayLarge,
                color = MaterialTheme.colorScheme.onBackground,
                fontWeight = FontWeight.Black
            )

            Text(
                text = "Configure application options",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(bottom = 8.dp)
            )

            // Appearance (Light / Dark / System)
            GlassCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(
                            imageVector = Icons.Default.DarkMode,
                            contentDescription = "Appearance",
                            tint = MaterialTheme.colorScheme.primary
                        )
                        Spacer(modifier = Modifier.width(12.dp))
                        Text(
                            text = "Appearance",
                            color = MaterialTheme.colorScheme.onSurface,
                            fontWeight = FontWeight.Bold,
                            style = MaterialTheme.typography.titleLarge
                        )
                    }
                    Spacer(modifier = Modifier.height(12.dp))
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(16.dp))
                            .background(MaterialTheme.colorScheme.surfaceVariant)
                            .padding(4.dp),
                        horizontalArrangement = Arrangement.spacedBy(4.dp)
                    ) {
                        ThemeMode.entries.forEach { mode ->
                            val isSelected = themeMode == mode
                            val label = when (mode) {
                                ThemeMode.SYSTEM -> "System"
                                ThemeMode.LIGHT -> "Light"
                                ThemeMode.DARK -> "Dark"
                            }
                            Text(
                                text = label,
                                color = if (isSelected) Color.White else MaterialTheme.colorScheme.onSurfaceVariant,
                                fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium,
                                style = MaterialTheme.typography.bodyMedium,
                                modifier = Modifier
                                    .weight(1f)
                                    .clip(RoundedCornerShape(12.dp))
                                    .background(if (isSelected) MaterialTheme.colorScheme.primary else Color.Transparent)
                                    .clickable { viewModel.setThemeMode(context, mode) }
                                    .padding(vertical = 10.dp),
                                textAlign = androidx.compose.ui.text.style.TextAlign.Center
                            )
                        }
                    }
                }
            }

            // Simultaneous Downloads
            GlassCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(
                                imageVector = Icons.Default.Speed,
                                contentDescription = "Concurrent Downloads",
                                tint = MaterialTheme.colorScheme.primary
                            )
                            Spacer(modifier = Modifier.width(12.dp))
                            Text(
                                text = "Simultaneous Downloads",
                                color = MaterialTheme.colorScheme.onSurface,
                                fontWeight = FontWeight.Bold,
                                style = MaterialTheme.typography.titleMedium
                            )
                        }
                        Text(
                            text = "$maxConcurrent tracks",
                            color = MaterialTheme.colorScheme.primary,
                            fontWeight = FontWeight.Bold,
                            style = MaterialTheme.typography.bodyMedium
                        )
                    }
                    Spacer(modifier = Modifier.height(6.dp))
                    Text(
                        text = "Download multiple tracks together instead of waiting one by one.",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        style = MaterialTheme.typography.bodySmall
                    )
                    Slider(
                        value = maxConcurrent.toFloat(),
                        onValueChange = { viewModel.setMaxConcurrentDownloads(context, it.toInt()) },
                        valueRange = 1f..4f,
                        steps = 2,
                        colors = SliderDefaults.colors(
                            thumbColor = MaterialTheme.colorScheme.primary,
                            activeTrackColor = MaterialTheme.colorScheme.primary
                        )
                    )
                }
            }

            // Storage Section (Native Folder Picker)
            GlassCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(
                            imageVector = Icons.Default.Storage,
                            contentDescription = "Storage",
                            tint = MaterialTheme.colorScheme.primary
                        )
                        Spacer(modifier = Modifier.width(12.dp))
                        Text(
                            text = "Storage Location",
                            color = MaterialTheme.colorScheme.onSurface,
                            fontWeight = FontWeight.Bold,
                            style = MaterialTheme.typography.titleLarge
                        )
                    }
                    Spacer(modifier = Modifier.height(10.dp))
                    Text(
                        text = displayStoragePath,
                        color = MaterialTheme.colorScheme.onSurface,
                        style = MaterialTheme.typography.bodyMedium,
                        fontWeight = FontWeight.Medium,
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .background(MaterialTheme.colorScheme.surfaceVariant)
                            .padding(12.dp)
                    )
                    Spacer(modifier = Modifier.height(12.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        GradientButton(
                            onClick = { folderPickerLauncher.launch(null) },
                            modifier = Modifier.weight(1f)
                        ) {
                            Icon(
                                imageVector = Icons.Default.FolderOpen,
                                contentDescription = "Choose Folder",
                                modifier = Modifier.size(18.dp)
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text("Choose Folder")
                        }
                        if (downloadDirectory.isNotBlank()) {
                            TextButton(
                                onClick = {
                                    downloadDirectory = ""
                                    viewModel.saveSettings(
                                        context, "", cookiesPath, proxyUrl,
                                        defaultAudioFormat, defaultAudioQuality,
                                        defaultVideoFormat, defaultVideoQuality
                                    )
                                }
                            ) {
                                Text("Reset")
                            }
                        }
                    }
                }
            }

            // Network and Auth Settings
            GlassCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(
                            imageVector = Icons.Default.Language,
                            contentDescription = "Network",
                            tint = MaterialTheme.colorScheme.primary
                        )
                        Spacer(modifier = Modifier.width(12.dp))
                        Text(
                            text = "Network & Authentication",
                            color = MaterialTheme.colorScheme.onSurface,
                            fontWeight = FontWeight.Bold,
                            style = MaterialTheme.typography.titleLarge
                        )
                    }
                    Spacer(modifier = Modifier.height(12.dp))

                    SettingsTextField(
                        value = proxyUrl,
                        onValueChange = { proxyUrl = it },
                        label = "Proxy Server URL",
                        placeholder = "e.g., http://127.0.0.1:8080 or socks5://user:pass@host:port"
                    )

                    Spacer(modifier = Modifier.height(12.dp))

                    SettingsTextField(
                        value = cookiesPath,
                        onValueChange = { cookiesPath = it },
                        label = "Netscape Cookies File Path",
                        placeholder = "e.g., /sdcard/Download/cookies.txt"
                    )
                }
            }

            // Default Presets Settings
            GlassCard(modifier = Modifier.fillMaxWidth()) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(
                            imageVector = Icons.Default.Settings,
                            contentDescription = "Presets",
                            tint = MaterialTheme.colorScheme.primary
                        )
                        Spacer(modifier = Modifier.width(12.dp))
                        Text(
                            text = "Default Presets",
                            color = MaterialTheme.colorScheme.onSurface,
                            fontWeight = FontWeight.Bold,
                            style = MaterialTheme.typography.titleLarge
                        )
                    }
                    Spacer(modifier = Modifier.height(4.dp))

                    // Audio Presets
                    Text(
                        text = "Default Audio Format",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        style = MaterialTheme.typography.bodyMedium,
                        fontWeight = FontWeight.Medium
                    )
                    GlassDropdown(
                        options = audioFormats,
                        selectedOption = audioFormats.firstOrNull { it.first == defaultAudioFormat } ?: audioFormats.first(),
                        onOptionSelected = { defaultAudioFormat = it.first },
                        labelProvider = { it.second }
                    )

                    Text(
                        text = "Default Audio Quality",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        style = MaterialTheme.typography.bodyMedium,
                        fontWeight = FontWeight.Medium
                    )
                    GlassDropdown(
                        options = audioQualities,
                        selectedOption = audioQualities.firstOrNull { it.first == defaultAudioQuality } ?: audioQualities.first(),
                        onOptionSelected = { defaultAudioQuality = it.first },
                        labelProvider = { it.second }
                    )

                    // Video Presets
                    Text(
                        text = "Default Video Format",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        style = MaterialTheme.typography.bodyMedium,
                        fontWeight = FontWeight.Medium
                    )
                    GlassDropdown(
                        options = videoFormats,
                        selectedOption = videoFormats.firstOrNull { it.first == defaultVideoFormat } ?: videoFormats.first(),
                        onOptionSelected = { defaultVideoFormat = it.first },
                        labelProvider = { it.second }
                    )

                    Text(
                        text = "Default Video Quality Preset",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        style = MaterialTheme.typography.bodyMedium,
                        fontWeight = FontWeight.Medium
                    )
                    GlassDropdown(
                        options = videoQualities,
                        selectedOption = videoQualities.firstOrNull { it.first == defaultVideoQuality } ?: videoQualities.first(),
                        onOptionSelected = { defaultVideoQuality = it.first },
                        labelProvider = { it.second }
                    )
                }
            }

            // Save Button
            GradientButton(
                onClick = {
                    viewModel.saveSettings(
                        context = context,
                        downloadDirectory = downloadDirectory,
                        cookiesPath = cookiesPath,
                        proxyUrl = proxyUrl,
                        defaultAudioFormat = defaultAudioFormat,
                        defaultAudioQuality = defaultAudioQuality,
                        defaultVideoFormat = defaultVideoFormat,
                        defaultVideoQuality = defaultVideoQuality
                    )
                },
                modifier = Modifier.fillMaxWidth()
            ) {
                Icon(
                    imageVector = Icons.Default.Save,
                    contentDescription = "Save settings"
                )
                Spacer(modifier = Modifier.width(8.dp))
                Text("Save Settings & Presets")
            }

            // Engine Section
            GlassCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(
                            imageVector = Icons.Default.Terminal,
                            contentDescription = "Engine",
                            tint = MaterialTheme.colorScheme.primary
                        )
                        Spacer(modifier = Modifier.width(12.dp))
                        Text(
                            text = "Download Engine",
                            color = MaterialTheme.colorScheme.onSurface,
                            fontWeight = FontWeight.Bold,
                            style = MaterialTheme.typography.titleLarge
                        )
                    }
                    Spacer(modifier = Modifier.height(12.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column {
                            Text(
                                text = "yt-dlp version",
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                style = MaterialTheme.typography.bodyMedium
                            )
                            Text(
                                text = ytDlpVersion,
                                color = MaterialTheme.colorScheme.onSurface,
                                style = MaterialTheme.typography.bodyLarge,
                                fontWeight = FontWeight.Bold
                            )
                        }
                    }

                    Spacer(modifier = Modifier.height(16.dp))

                    GradientButton(
                        onClick = { viewModel.updateYtDlp(context) },
                        enabled = !isUpdating,
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        if (isUpdating) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(20.dp),
                                color = Color.Black,
                                strokeWidth = 2.dp
                            )
                        } else {
                            Icon(
                                imageVector = Icons.Default.Refresh,
                                contentDescription = "Update"
                            )
                        }
                        Spacer(modifier = Modifier.width(8.dp))
                        Text("Update yt-dlp Engine")
                    }

                    updateStatus?.let {
                        Spacer(modifier = Modifier.height(8.dp))
                        Text(
                            text = it,
                            color = MaterialTheme.colorScheme.primary,
                            style = MaterialTheme.typography.bodyMedium
                        )
                    }
                }
            }

            // About Section
            GlassCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(
                            imageVector = Icons.Default.Info,
                            contentDescription = "About",
                            tint = MaterialTheme.colorScheme.primary
                        )
                        Spacer(modifier = Modifier.width(12.dp))
                        Text(
                            text = "About UniGrab",
                            color = MaterialTheme.colorScheme.onSurface,
                            fontWeight = FontWeight.Bold,
                            style = MaterialTheme.typography.titleLarge
                        )
                    }
                    Spacer(modifier = Modifier.height(12.dp))
                    Text(
                        text = "UniGrab is an open source, fully client-side downloader. No servers are used to parse links or download media.",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        style = MaterialTheme.typography.bodyMedium
                    )
                    Spacer(modifier = Modifier.height(12.dp))
                    Text(
                        text = "License: GPL-3.0 (Trusted Open Source)",
                        color = MaterialTheme.colorScheme.onSurface,
                        style = MaterialTheme.typography.bodyMedium,
                        fontWeight = FontWeight.SemiBold
                    )
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = "Privacy: 100% Offline & Private",
                        color = MaterialTheme.colorScheme.onSurface,
                        style = MaterialTheme.typography.bodyMedium,
                        fontWeight = FontWeight.SemiBold
                    )
                }
            }
        }
    }
}

@Composable
fun SettingsTextField(
    value: String,
    onValueChange: (String) -> Unit,
    label: String,
    placeholder: String,
    modifier: Modifier = Modifier
) {
    Column(modifier = modifier.fillMaxWidth()) {
        Text(
            text = label,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            style = MaterialTheme.typography.bodyMedium,
            fontWeight = FontWeight.Medium,
            modifier = Modifier.padding(bottom = 6.dp)
        )
        OutlinedTextField(
            value = value,
            onValueChange = onValueChange,
            placeholder = { Text(placeholder, color = MaterialTheme.colorScheme.onSurfaceVariant) },
            singleLine = true,
            modifier = Modifier
                .fillMaxWidth()
                .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(12.dp))
                .clip(RoundedCornerShape(12.dp))
                .background(MaterialTheme.colorScheme.surfaceVariant),
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = MaterialTheme.colorScheme.primary,
                unfocusedBorderColor = Color.Transparent,
                focusedTextColor = MaterialTheme.colorScheme.onSurface,
                unfocusedTextColor = MaterialTheme.colorScheme.onSurface,
                cursorColor = MaterialTheme.colorScheme.primary
            )
        )
    }
}
