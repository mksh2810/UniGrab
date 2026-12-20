package com.unigrab.app.ui.screens.download

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.Link
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.buildAnnotatedString
import android.widget.Toast
import androidx.compose.ui.text.style.TextOverflow
import com.unigrab.app.ui.components.formatDuration
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.unigrab.app.data.local.entity.DownloadMode
import com.unigrab.app.ui.components.AuraBackground
import com.unigrab.app.ui.components.GlassCard
import com.unigrab.app.ui.components.GlassDropdown
import com.unigrab.app.ui.components.GradientButton
import com.unigrab.app.ui.components.ModeSelector
import com.unigrab.app.ui.components.TrackListItem
import com.unigrab.app.ui.theme.ErrorRed
import com.unigrab.app.ui.theme.GlassBorderColor
import com.unigrab.app.ui.theme.GlassColor
import com.unigrab.app.ui.theme.PrimaryCyan
import com.unigrab.app.ui.theme.TextPrimary
import com.unigrab.app.ui.theme.TextSecondary

@Composable
fun DownloadScreen(
    viewModel: DownloadViewModel,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val keyboardController = LocalSoftwareKeyboardController.current

    val url by viewModel.url.collectAsState()
    val isLoading by viewModel.isLoading.collectAsState()
    val error by viewModel.error.collectAsState()
    val mediaInfo by viewModel.mediaInfo.collectAsState()
    val selectedMode by viewModel.selectedMode.collectAsState()
    val selectedFormat by viewModel.selectedFormat.collectAsState()
    val qualityPreset by viewModel.qualityPreset.collectAsState()
    val convertToMp3 by viewModel.convertToMp3.collectAsState()
    val useAria2c by viewModel.useAria2c.collectAsState()
    val embedThumbnail by viewModel.embedThumbnail.collectAsState()
    val geoBypass by viewModel.geoBypass.collectAsState()
    val subtitles by viewModel.subtitles.collectAsState()
    val threads by viewModel.threads.collectAsState()

    val scrollState = rememberScrollState()
    var showAgeGateDialog by androidx.compose.runtime.remember { androidx.compose.runtime.mutableStateOf(false) }
    var onConfirmAction by androidx.compose.runtime.remember { androidx.compose.runtime.mutableStateOf<(() -> Unit)?>(null) }

    val handleUrlAction = { action: () -> Unit ->
        val isAdult = url.lowercase().let { urlLower ->
            listOf("pornhub", "xvideos", "xnxx", "redtube", "pornhat", "rule34", "youporn", "hqporner", "brazzers", "chaturbate", "onlyfans", "spankbang")
                .any { urlLower.contains(it) }
        }
        if (isAdult) {
            onConfirmAction = action
            showAgeGateDialog = true
        } else {
            action()
        }
    }

    val qualityPresets = listOf(
        "best" to "Best Quality",
        "1080p" to "1080p Max",
        "720p" to "720p Max",
        "480p" to "480p Max"
    )

    AuraBackground(modifier = modifier) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(scrollState)
                .padding(16.dp)
                .padding(bottom = 80.dp), // avoid bottom navigation bar overlap
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            val discTransition = rememberInfiniteTransition(label = "disc3D")
            val discRotation by discTransition.animateFloat(
                initialValue = 0f,
                targetValue = 360f,
                animationSpec = infiniteRepeatable(
                    animation = tween(8000, easing = LinearEasing),
                    repeatMode = RepeatMode.Restart
                ),
                label = "discSpin"
            )

            Spacer(modifier = Modifier.height(12.dp))

            // Top Spatial Pill Header with 3D Rotating Disc Emblem
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column {
                    Text(
                        text = "UniGrab",
                        style = MaterialTheme.typography.displayLarge,
                        color = MaterialTheme.colorScheme.onBackground,
                        fontWeight = FontWeight.Black
                    )
                    Text(
                        text = "Spatial Media Grabber",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }

                Box(
                    modifier = Modifier
                        .size(54.dp)
                        .graphicsLayer {
                            rotationZ = discRotation
                            rotationY = 18f
                            cameraDistance = 12f * density
                        }
                        .clip(RoundedCornerShape(27.dp))
                        .background(
                            Brush.sweepGradient(
                                listOf(
                                    MaterialTheme.colorScheme.primary,
                                    MaterialTheme.colorScheme.secondary,
                                    MaterialTheme.colorScheme.tertiary,
                                    MaterialTheme.colorScheme.primary
                                )
                            )
                        )
                        .border(2.dp, MaterialTheme.colorScheme.surface, RoundedCornerShape(27.dp)),
                    contentAlignment = Alignment.Center
                ) {
                    Box(
                        modifier = Modifier
                            .size(16.dp)
                            .clip(RoundedCornerShape(8.dp))
                            .background(MaterialTheme.colorScheme.surface)
                    )
                }
            }

            Spacer(modifier = Modifier.height(16.dp))

            // 2-up Spatial Bento Info Row
            val prefs = context.getSharedPreferences("unigrab_prefs", android.content.Context.MODE_PRIVATE)
            val parallelCount = prefs.getInt("max_concurrent_downloads", 2).coerceIn(1, 4)
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(bottom = 12.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                GlassCard(
                    modifier = Modifier.weight(1f),
                    cornerRadius = 20.dp,
                    enable3DTilt = true
                ) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Text(
                            text = "${parallelCount}x Parallel",
                            style = MaterialTheme.typography.titleMedium,
                            color = MaterialTheme.colorScheme.primary,
                            fontWeight = FontWeight.Black
                        )
                        Text(
                            text = "yt-dlp + Aria2c",
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }
                GlassCard(
                    modifier = Modifier.weight(1f),
                    cornerRadius = 20.dp,
                    enable3DTilt = true
                ) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Text(
                            text = "1,800+ Sites",
                            style = MaterialTheme.typography.titleMedium,
                            color = MaterialTheme.colorScheme.secondary,
                            fontWeight = FontWeight.Black
                        )
                        Text(
                            text = "Suno AI • YT • More",
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }
            }

            // Supported Platforms Chip Strip
            val supportedPlatforms = listOf(
                "YouTube", "Suno AI", "Spotify", "Instagram", "TikTok",
                "SoundCloud", "Reddit", "Twitch", "Twitter / X", "1,800+ Sites"
            )
            LazyRow(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(bottom = 16.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                contentPadding = PaddingValues(horizontal = 2.dp)
            ) {
                items(supportedPlatforms) { platform ->
                    Text(
                        text = platform,
                        color = if (platform == "1,800+ Sites") MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.SemiBold,
                        modifier = Modifier
                            .clip(RoundedCornerShape(50))
                            .background(MaterialTheme.colorScheme.surface)
                            .border(
                                1.dp,
                                if (platform == "1,800+ Sites") MaterialTheme.colorScheme.primary.copy(alpha = 0.45f) else MaterialTheme.colorScheme.outline,
                                RoundedCornerShape(50)
                            )
                            .padding(horizontal = 12.dp, vertical = 6.dp)
                    )
                }
            }

            // Input Card containing Mode Selector and URL input
            GlassCard(
                modifier = Modifier.fillMaxWidth(),
                enable3DTilt = true
            ) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(14.dp)
                ) {
                    ModeSelector(
                        selectedMode = selectedMode,
                        onModeSelected = { viewModel.onModeChanged(it) }
                    )

                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(18.dp))
                            .background(MaterialTheme.colorScheme.surfaceVariant)
                            .padding(horizontal = 4.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        OutlinedTextField(
                            value = url,
                            onValueChange = { viewModel.onUrlChanged(it) },
                            placeholder = {
                                Text(
                                    "Paste link to grab...",
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            },
                            leadingIcon = {
                                Icon(
                                    imageVector = Icons.Default.Link,
                                    contentDescription = "Link",
                                    tint = MaterialTheme.colorScheme.primary
                                )
                            },
                            trailingIcon = {
                                if (url.isNotEmpty()) {
                                    IconButton(onClick = { viewModel.clearSearch() }) {
                                        Icon(
                                            imageVector = Icons.Default.Close,
                                            contentDescription = "Clear",
                                            tint = MaterialTheme.colorScheme.onSurfaceVariant
                                        )
                                    }
                                }
                            },
                            modifier = Modifier
                                .weight(1f)
                                .border(0.dp, Color.Transparent),
                            colors = OutlinedTextFieldDefaults.colors(
                                focusedBorderColor = Color.Transparent,
                                unfocusedBorderColor = Color.Transparent,
                                focusedTextColor = MaterialTheme.colorScheme.onSurface,
                                unfocusedTextColor = MaterialTheme.colorScheme.onSurface,
                                cursorColor = MaterialTheme.colorScheme.primary
                            ),
                            singleLine = true,
                            keyboardOptions = KeyboardOptions(
                                keyboardType = KeyboardType.Uri,
                                imeAction = ImeAction.Search
                            ),
                            keyboardActions = KeyboardActions(
                                onSearch = {
                                    handleUrlAction {
                                        viewModel.searchUrl(context)
                                    }
                                    keyboardController?.hide()
                                }
                            )
                        )

                        Spacer(modifier = Modifier.width(4.dp))

                        IconButton(
                            onClick = {
                                handleUrlAction {
                                    viewModel.searchUrl(context)
                                }
                                keyboardController?.hide()
                            },
                            modifier = Modifier
                                .size(46.dp)
                                .clip(RoundedCornerShape(14.dp))
                                .background(MaterialTheme.colorScheme.primary)
                        ) {
                            Icon(
                                imageVector = Icons.Default.Search,
                                contentDescription = "Search",
                                tint = Color.White
                            )
                        }
                    }

                    // Instant 1-Tap Quick Grab (skips pre-fetch getInfo() for faster startup)
                    if (url.isNotBlank() && mediaInfo == null && !isLoading) {
                        GradientButton(
                            onClick = {
                                handleUrlAction {
                                    viewModel.startDownload(context)
                                }
                                keyboardController?.hide()
                            },
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Icon(
                                imageVector = Icons.Default.Download,
                                contentDescription = "Quick Grab",
                                modifier = Modifier.size(18.dp)
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = "Quick Grab (Instant Start)",
                                fontWeight = FontWeight.Bold
                            )
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.height(16.dp))

            // Loading / Error states
            if (isLoading) {
                CircularProgressIndicator(
                    modifier = Modifier.padding(32.dp),
                    color = PrimaryCyan
                )
            }

            AnimatedVisibility(visible = error != null) {
                error?.let { errText ->
                    val clipboardManager = LocalClipboardManager.current
                    GlassCard(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(bottom = 16.dp)
                    ) {
                        Column(
                            modifier = Modifier.padding(16.dp)
                        ) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text(
                                    text = "Grab Error",
                                    color = ErrorRed,
                                    fontWeight = FontWeight.Bold,
                                    style = MaterialTheme.typography.titleLarge
                                )
                                IconButton(
                                    onClick = {
                                        clipboardManager.setText(buildAnnotatedString { append(errText) })
                                        Toast.makeText(context, "Error copied to clipboard", Toast.LENGTH_SHORT).show()
                                    },
                                    modifier = Modifier.size(32.dp)
                                ) {
                                    Icon(
                                        imageVector = Icons.Default.ContentCopy,
                                        contentDescription = "Copy Error",
                                        tint = PrimaryCyan,
                                        modifier = Modifier.size(18.dp)
                                    )
                                }
                            }
                            Spacer(modifier = Modifier.height(4.dp))
                            Text(
                                text = errText,
                                color = TextPrimary,
                                style = MaterialTheme.typography.bodyMedium
                            )
                        }
                    }
                }
            }

            // Results options
            AnimatedVisibility(visible = mediaInfo != null) {
                mediaInfo?.let { info ->
                    Column(
                        modifier = Modifier.fillMaxWidth(),
                        verticalArrangement = Arrangement.spacedBy(16.dp)
                    ) {
                        TrackListItem(mediaInfo = info)

                        if (!info.playlistEntries.isNullOrEmpty()) {
                            GlassCard(
                                modifier = Modifier.fillMaxWidth()
                            ) {
                                Column(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .padding(16.dp),
                                    verticalArrangement = Arrangement.spacedBy(8.dp)
                                ) {
                                    Text(
                                        text = "Playlist Tracks (${info.playlistEntries.size})",
                                        color = TextPrimary,
                                        fontWeight = FontWeight.Bold,
                                        style = MaterialTheme.typography.titleMedium
                                    )
                                    Spacer(modifier = Modifier.height(4.dp))
                                    info.playlistEntries.forEachIndexed { index, entry ->
                                        Row(
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .padding(vertical = 4.dp),
                                            verticalAlignment = Alignment.CenterVertically
                                        ) {
                                            Text(
                                                text = "${index + 1}.",
                                                color = PrimaryCyan,
                                                fontWeight = FontWeight.Bold,
                                                modifier = Modifier.width(28.dp)
                                            )
                                            Column(
                                                modifier = Modifier.weight(1f)
                                            ) {
                                                Text(
                                                    text = entry.title,
                                                    color = TextPrimary,
                                                    fontWeight = FontWeight.SemiBold,
                                                    maxLines = 1,
                                                    overflow = TextOverflow.Ellipsis
                                                )
                                                if (!entry.uploader.isNullOrBlank()) {
                                                    Text(
                                                        text = entry.uploader,
                                                        color = TextSecondary,
                                                        style = MaterialTheme.typography.bodySmall,
                                                        maxLines = 1,
                                                        overflow = TextOverflow.Ellipsis
                                                    )
                                                }
                                            }
                                            Spacer(modifier = Modifier.width(8.dp))
                                            Text(
                                                text = formatDuration(entry.durationSeconds),
                                                color = TextSecondary,
                                                style = MaterialTheme.typography.bodySmall
                                            )
                                        }
                                    }
                                }
                            }
                        }

                        // Simplified format selections
                        val audioOptions = listOf(
                            "mp3" to "MP3 (Default)",
                            "flac" to "Best Audio (FLAC)",
                            "m4a" to "M4A",
                            "aac" to "AAC",
                            "wav" to "WAV",
                            "opus" to "OPUS",
                            "ogg" to "OGG"
                        )

                        val videoOptions = listOf(
                            null to "Best Video + Best Audio (Default)",
                            "mp4" to "MP4 Container",
                            "webm" to "WebM Container",
                            "mkv" to "MKV Container"
                        )

                        GlassCard(
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Column(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(16.dp),
                                verticalArrangement = Arrangement.spacedBy(16.dp)
                            ) {
                                Text(
                                    text = "Download Settings",
                                    color = TextPrimary,
                                    fontWeight = FontWeight.Bold,
                                    style = MaterialTheme.typography.titleLarge
                                )

                                if (selectedMode == DownloadMode.AUDIO) {
                                    Column(
                                        modifier = Modifier.fillMaxWidth(),
                                        verticalArrangement = Arrangement.spacedBy(8.dp)
                                    ) {
                                        Text(
                                            text = "Audio Format",
                                            color = TextPrimary,
                                            fontWeight = FontWeight.Medium
                                        )
                                        GlassDropdown(
                                            options = audioOptions,
                                            selectedOption = audioOptions.find { it.first == selectedFormat } ?: audioOptions.first(),
                                            onOptionSelected = { viewModel.onFormatChanged(it.first) },
                                            labelProvider = { it.second }
                                        )
                                    }

                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        verticalAlignment = Alignment.CenterVertically
                                    ) {
                                        Column(modifier = Modifier.weight(1f)) {
                                            Text(
                                                text = "Convert to MP3",
                                                color = TextPrimary,
                                                fontWeight = FontWeight.Medium
                                            )
                                            Text(
                                                text = "Post-process audio to MP3 format",
                                                color = TextSecondary,
                                                style = MaterialTheme.typography.bodyMedium
                                            )
                                        }
                                        Switch(
                                            checked = convertToMp3,
                                            onCheckedChange = { viewModel.onConvertToMp3Changed(it) },
                                            colors = SwitchDefaults.colors(
                                                checkedThumbColor = PrimaryCyan,
                                                checkedTrackColor = Color(0x1F00F0FF)
                                            )
                                        )
                                    }
                                } else {
                                    Column(
                                        modifier = Modifier.fillMaxWidth(),
                                        verticalArrangement = Arrangement.spacedBy(12.dp)
                                    ) {
                                        Text(
                                            text = "Video Format",
                                            color = TextPrimary,
                                            fontWeight = FontWeight.Medium
                                        )
                                        GlassDropdown(
                                            options = videoOptions,
                                            selectedOption = videoOptions.find { it.first == selectedFormat } ?: videoOptions.first(),
                                            onOptionSelected = { viewModel.onFormatChanged(it.first) },
                                            labelProvider = { it.second }
                                        )

                                        if (selectedFormat == null) {
                                            Text(
                                                text = "Resolution Preset",
                                                color = TextPrimary,
                                                fontWeight = FontWeight.Medium
                                            )
                                            GlassDropdown(
                                                options = qualityPresets,
                                                selectedOption = qualityPresets.first { it.first == qualityPreset },
                                                onOptionSelected = { viewModel.onPresetChanged(it.first) },
                                                labelProvider = { it.second }
                                            )
                                        }
                                    }
                                }

                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Column(modifier = Modifier.weight(1f)) {
                                        Text(
                                            text = "Accelerated Download (Aria2c)",
                                            color = TextPrimary,
                                            fontWeight = FontWeight.Medium
                                        )
                                        Text(
                                            text = "Use multi-threaded downloads",
                                            color = TextSecondary,
                                            style = MaterialTheme.typography.bodyMedium
                                        )
                                    }
                                    Switch(
                                        checked = useAria2c,
                                        onCheckedChange = { viewModel.onUseAria2cChanged(it) },
                                        colors = SwitchDefaults.colors(
                                            checkedThumbColor = PrimaryCyan,
                                            checkedTrackColor = Color(0x1F00F0FF)
                                        )
                                    )
                                }

                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Column(modifier = Modifier.weight(1f)) {
                                        Text(
                                            text = "Embed Album Cover / Thumbnail",
                                            color = TextPrimary,
                                            fontWeight = FontWeight.Medium
                                        )
                                        Text(
                                            text = "Save media metadata cover art to file",
                                            color = TextSecondary,
                                            style = MaterialTheme.typography.bodyMedium
                                        )
                                    }
                                    Switch(
                                        checked = embedThumbnail,
                                        onCheckedChange = { viewModel.onEmbedThumbnailChanged(it) },
                                        colors = SwitchDefaults.colors(
                                            checkedThumbColor = PrimaryCyan,
                                            checkedTrackColor = Color(0x1F00F0FF)
                                        )
                                    )
                                }

                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Column(modifier = Modifier.weight(1f)) {
                                        Text(
                                            text = "Bypass Geo Restrictions",
                                            color = TextPrimary,
                                            fontWeight = FontWeight.Medium
                                        )
                                        Text(
                                            text = "Attempt bypass of geographic locks",
                                            color = TextSecondary,
                                            style = MaterialTheme.typography.bodyMedium
                                        )
                                    }
                                    Switch(
                                        checked = geoBypass,
                                        onCheckedChange = { viewModel.onGeoBypassChanged(it) },
                                        colors = SwitchDefaults.colors(
                                            checkedThumbColor = PrimaryCyan,
                                            checkedTrackColor = Color(0x1F00F0FF)
                                        )
                                    )
                                }

                                if (selectedMode == DownloadMode.VIDEO) {
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        verticalAlignment = Alignment.CenterVertically
                                    ) {
                                        Column(modifier = Modifier.weight(1f)) {
                                            Text(
                                                text = "Download Subtitles",
                                                color = TextPrimary,
                                                fontWeight = FontWeight.Medium
                                            )
                                            Text(
                                                text = "Download all available subtitles for video",
                                                color = TextSecondary,
                                                style = MaterialTheme.typography.bodyMedium
                                            )
                                        }
                                        Switch(
                                            checked = subtitles,
                                            onCheckedChange = { viewModel.onSubtitlesChanged(it) },
                                            colors = SwitchDefaults.colors(
                                                checkedThumbColor = PrimaryCyan,
                                                checkedTrackColor = Color(0x1F00F0FF)
                                            )
                                        )
                                    }
                                }

                                Column(modifier = Modifier.fillMaxWidth()) {
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.SpaceBetween,
                                        verticalAlignment = Alignment.CenterVertically
                                    ) {
                                        Text(
                                            text = "Concurrent Download Threads",
                                            color = TextPrimary,
                                            fontWeight = FontWeight.Medium
                                        )
                                        Text(
                                            text = "$threads Threads",
                                            color = PrimaryCyan,
                                            fontWeight = FontWeight.Bold,
                                            style = MaterialTheme.typography.bodyMedium
                                        )
                                    }
                                    Slider(
                                        value = threads.toFloat(),
                                        onValueChange = { viewModel.onThreadsChanged(it.toInt()) },
                                        valueRange = 1f..8f,
                                        steps = 6,
                                        colors = SliderDefaults.colors(
                                            thumbColor = PrimaryCyan,
                                            activeTrackColor = PrimaryCyan,
                                            inactiveTrackColor = Color(0x1F00F0FF)
                                        )
                                    )
                                }

                                Spacer(modifier = Modifier.height(8.dp))

                                 GradientButton(
                                    onClick = {
                                        handleUrlAction {
                                            viewModel.startDownload(context)
                                        }
                                    },
                                    modifier = Modifier.fillMaxWidth()
                                ) {
                                    Icon(
                                        imageVector = Icons.Default.Download,
                                        contentDescription = "Download"
                                    )
                                    Spacer(modifier = Modifier.width(8.dp))
                                    Text("Grab Media")
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    if (showAgeGateDialog) {
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { showAgeGateDialog = false },
            title = {
                Text(
                    text = "18+ Age Confirmation",
                    color = TextPrimary,
                    fontWeight = FontWeight.Bold
                )
            },
            text = {
                Text(
                    text = "This link appears to be from an adult website. By proceeding, you confirm that you are 18 years or older.\n\nNote: If this website is restricted in your region, please ensure you are connected to a working VPN to download.",
                    color = TextSecondary
                )
            },
            confirmButton = {
                androidx.compose.material3.TextButton(
                    onClick = {
                        showAgeGateDialog = false
                        onConfirmAction?.invoke()
                    }
                ) {
                    Text("Confirm", color = PrimaryCyan)
                }
            },
            dismissButton = {
                androidx.compose.material3.TextButton(
                    onClick = { showAgeGateDialog = false }
                ) {
                    Text("Cancel", color = TextSecondary)
                }
            },
            containerColor = GlassColor,
            modifier = Modifier.border(1.dp, GlassBorderColor, RoundedCornerShape(16.dp))
        )
    }
}
