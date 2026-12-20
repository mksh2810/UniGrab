package com.unigrab.app.ui.theme

import androidx.compose.ui.graphics.Color

// Brand & Accent Colors (Crisp Cobalt / Indigo + Emerald)
val BrandPrimary = Color(0xFF4F46E5) // Electric Indigo
val BrandPrimaryLight = Color(0xFF4338CA)
val BrandSecondary = Color(0xFF0EA5E9) // Sky Blue
val BrandTertiary = Color(0xFF10B981) // Emerald

// Dark Palette (Slate Obsidian)
val DarkBackground = Color(0xFF0B0F17)
val DarkSurface = Color(0xFF131924)
val DarkSurfaceVariant = Color(0xFF1C2434)
val DarkBorder = Color(0xFF263042)
val DarkTextPrimary = Color(0xFFF8FAFC)
val DarkTextSecondary = Color(0xFF94A3B8)

// Light Palette (Crisp Porcelain & Slate)
val LightBackground = Color(0xFFF8FAFC)
val LightSurface = Color(0xFFFFFFFF)
val LightSurfaceVariant = Color(0xFFF1F5F9)
val LightBorder = Color(0xFFE2E8F0)
val LightTextPrimary = Color(0xFF0F172A)
val LightTextSecondary = Color(0xFF64748B)

// Semantic Status Colors
val SuccessGreen = Color(0xFF10B981)
val WarningYellow = Color(0xFFF59E0B)
val ErrorRed = Color(0xFFEF4444)

// Legacy aliases mapped to new palette for compatibility across screens
val PrimaryCyan = BrandPrimary
val SecondaryPurple = BrandSecondary
val AccentPink = BrandTertiary
val TextPrimary = DarkTextPrimary
val TextSecondary = DarkTextSecondary
val TextMuted = Color(0xFF64748B)
val HairlineBorder = DarkBorder
val GlassColor = DarkSurface
val GlassBorderColor = DarkBorder
val NeonCyanGradient = listOf(BrandPrimary, BrandSecondary)
val AuraCyan = Color(0x144F46E5)
val AuraPurple = Color(0x140EA5E9)
