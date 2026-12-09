package uz.hissobot.app.ui

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

val Navy = Color(0xFF1D2330)
val Emerald = Color(0xFF0E9F6E)
val DebtRed = Color(0xFFD14343)
val Amber = Color(0xFFB7791F)
val Muted = Color(0xFF6B7280)

private val colors = lightColorScheme(
    primary = Navy,
    onPrimary = Color.White,
    primaryContainer = Color(0xFFE3E8F2),
    onPrimaryContainer = Navy,
    secondary = Emerald,
    onSecondary = Color.White,
    secondaryContainer = Color(0xFFD5F5E8),
    onSecondaryContainer = Color(0xFF064E3B),
    tertiary = Amber,
    background = Color(0xFFF4F6FA),
    onBackground = Color(0xFF111827),
    surface = Color(0xFFF4F6FA),
    onSurface = Color(0xFF111827),
    surfaceVariant = Color(0xFFE9EDF3),
    onSurfaceVariant = Color(0xFF4B5563),
    surfaceContainerLowest = Color.White,
    surfaceContainerLow = Color.White,
    surfaceContainer = Color(0xFFFFFFFF),
    surfaceContainerHigh = Color(0xFFF0F2F6),
    surfaceContainerHighest = Color(0xFFE9EDF3),
    error = DebtRed,
    outlineVariant = Color(0xFFE2E6ED),
)

private val shapes = Shapes(
    small = RoundedCornerShape(10.dp),
    medium = RoundedCornerShape(16.dp),
    large = RoundedCornerShape(22.dp),
)

@Composable
fun HissobotTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = colors, shapes = shapes, content = content)
}
