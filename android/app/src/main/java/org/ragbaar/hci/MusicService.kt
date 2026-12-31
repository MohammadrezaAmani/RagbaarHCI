package org.ragbaar.hci

import android.animation.ValueAnimator
import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.IBinder
import android.provider.Settings
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView

/**
 * Foreground playback service that owns the music engine and shows a floating
 * overlay: a draggable orb that expands into a control dock, matching the
 * desktop overlay concept. Music keeps playing while other apps are used.
 */
class MusicService : Service() {

    companion object {
        const val CHANNEL_ID = "ragbaar_playback"
        const val NOTIFICATION_ID = 41

        /** The single shared engine; created lazily by the service. */
        @Volatile var engine: MusicEngine? = null
            private set

        val windowColor = Color.parseColor("#0F141C")
        val panelColor = Color.parseColor("#1A222D")
        val panelHover = Color.parseColor("#202B38")
        val borderColor = Color.parseColor("#303B49")
        val accentColor = Color.parseColor("#8BE2B7")
        val accentText = Color.parseColor("#13251D")
        val textPrimary = Color.parseColor("#EDF2F7")
        val textMuted = Color.parseColor("#8F9DAD")
    }

    private var windowManager: WindowManager? = null
    private var overlay: OverlayController? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        windowManager = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        createNotificationChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        startForeground(NOTIFICATION_ID, buildNotification("Starting…"))

        if (engine == null) {
            engine = MusicEngine(this) { message, active ->
                updateStatus(message, active)
            }
        }
        if (overlay == null) {
            overlay = OverlayController(this).also { it.show() }
        }
        updateStatus("Ready · press play on the overlay or the app", false)
        return START_STICKY
    }

    override fun onDestroy() {
        overlay?.hide()
        overlay = null
        engine?.close()
        engine = null
        super.onDestroy()
    }

    private fun updateStatus(message: String, active: Boolean) {
        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        manager.notify(NOTIFICATION_ID, buildNotification(message))
        overlay?.setPlaying(active, message)
    }

    private fun buildNotification(text: String): Notification {
        val intent = PendingIntent.getActivity(
            this, 0,
            Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        return Notification.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_status)
            .setContentTitle("RagbaarHCI")
            .setContentText(text)
            .setContentIntent(intent)
            .setOngoing(true)
            .build()
    }

    private fun createNotificationChannel() {
        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val channel = NotificationChannel(
            CHANNEL_ID, "RagbaarHCI playback", NotificationManager.IMPORTANCE_LOW,
        ).apply { description = "Keeps music playing in the background" }
        manager.createNotificationChannel(channel)
    }

    // ─────────────────────────────────────────────────────────────────────
    // Floating overlay: draggable orb expanding into the dock
    // ─────────────────────────────────────────────────────────────────────

    private inner class OverlayController(private val context: Context) {

        private var bubble: View? = null
        private var dock: View? = null
        private var bubbleParams: WindowManager.LayoutParams? = null
        private var dockParams: WindowManager.LayoutParams? = null
        private var pulse: ValueAnimator? = null

        fun show() {
            // Without "Display over other apps" permission the overlay views
            // would throw; fall back to service-only playback silently.
            if (!Settings.canDrawOverlays(context)) return
            showBubble()
        }

        fun hide() {
            pulse?.cancel()
            bubble?.let { runCatching { windowManager?.removeView(it) } }
            dock?.let { runCatching { windowManager?.removeView(it) } }
            bubble = null
            dock = null
        }

        fun setPlaying(active: Boolean, message: String) {
            if (bubble == null) return
            dock?.let { view ->
                val play = view.findViewWithTag<TextView?>("play")
                if (play != null) {
                    play.text = if (active) "❙❙" else "▶"
                }
                val label = view.findViewWithTag<TextView?>("status")
                label?.text = message
            }
            if (active) startPulse() else stopPulse()
        }

        private fun startPulse() {
            if (pulse != null) return
            val target = bubble ?: return
            pulse = ValueAnimator.ofFloat(1.0f, 1.18f, 1.0f).apply {
                duration = 1400
                repeatCount = ValueAnimator.INFINITE
                addUpdateListener { animator ->
                    val scale = animator.animatedValue as Float
                    target.scaleX = scale
                    target.scaleY = scale
                }
                start()
            }
        }

        private fun stopPulse() {
            pulse?.cancel()
            pulse = null
            bubble?.animate()?.scaleX(1.0f)?.scaleY(1.0f)?.setDuration(200)?.start()
        }

        @SuppressLint("ClickableViewAccessibility")
        private fun showBubble() {
            if (!Settings.canDrawOverlays(context)) return
            val size = dp(56)
            val view = FrameLayout(context).apply {
                val orb = View(context).apply {
                    background = GradientDrawable().apply {
                        shape = GradientDrawable.OVAL
                        colors = intArrayOf(accentColor, Color.parseColor("#5FBF93"))
                        orientation = GradientDrawable.Orientation.TL_BR
                    }
                }
                addView(orb, FrameLayout.LayoutParams(size, size, Gravity.CENTER))
                val letter = TextView(context).apply {
                    text = "R"
                    setTextColor(accentText)
                    gravity = Gravity.CENTER
                    textSize = 22f
                    typeface = android.graphics.Typeface.DEFAULT_BOLD
                }
                addView(letter, FrameLayout.LayoutParams(size, size, Gravity.CENTER))
                setOnTouchListener(DragAndTapListener(
                    onTap = { toggleDock() },
                    onDrag = { dx, dy -> moveBubbleBy(dx, dy) },
                ))
            }

            val params = WindowManager.LayoutParams(
                size, size,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                    or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
                PixelFormat.TRANSLUCENT,
            ).apply {
                gravity = Gravity.TOP or Gravity.START
                x = dp(24)
                y = dp(160)
            }

            windowManager?.addView(view, params)
            bubble = view
            bubbleParams = params
        }

        private fun moveBubbleBy(dx: Int, dy: Int) {
            val view = bubble ?: return
            val params = bubbleParams ?: return
            val (screenW, screenH) = screenBounds()
            params.x = (params.x + dx).coerceIn(0, screenW - view.width)
            params.y = (params.y + dy).coerceIn(0, screenH - view.height)
            runCatching { windowManager?.updateViewLayout(view, params) }
        }

        private fun screenBounds(): Pair<Int, Int> {
            return if (Build.VERSION.SDK_INT >= 30) {
                val bounds = windowManager?.currentWindowMetrics?.bounds
                (bounds?.width() ?: 1080) to (bounds?.height() ?: 1920)
            } else {
                @Suppress("DEPRECATION")
                val display = windowManager?.defaultDisplay
                val point = android.graphics.Point()
                @Suppress("DEPRECATION")
                display?.getRealSize(point)
                (point.x.takeIf { it > 0 } ?: 1080) to (point.y.takeIf { it > 0 } ?: 1920)
            }
        }

        private fun toggleDock() {
            if (dock == null) showDock() else hideDock()
        }

        @SuppressLint("ClickableViewAccessibility")
        private fun showDock() {
            if (!Settings.canDrawOverlays(context)) return
            val params = WindowManager.LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                    or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
                PixelFormat.TRANSLUCENT,
            ).apply {
                gravity = Gravity.TOP or Gravity.START
                bubbleParams?.let {
                    x = (it.x + dp(64)).coerceAtMost(dp(400))
                    y = it.y
                }
            }

            val view = buildDockView()
            windowManager?.addView(view, params)
            dock = view
            dockParams = params
            setPlaying(engine?.running == true, "")
        }

        fun hideDock() {
            dock?.let { runCatching { windowManager?.removeView(it) } }
            dock = null
        }

        private fun buildDockView(): View {
            val music = engine
            val panel = LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(14), dp(12), dp(14), dp(12))
                background = GradientDrawable().apply {
                    setColor(Color.parseColor("#F0131820"))
                    cornerRadius = dp(18).toFloat()
                    setStroke(dp(1), borderColor)
                }
            }

            // Header: status + close
            val header = LinearLayout(context).apply { orientation = LinearLayout.HORIZONTAL }
            val status = TextView(context).apply {
                tag = "status"
                text = engine?.running?.let { "Playing" } ?: "Paused"
                setTextColor(textMuted)
                textSize = 11f
                maxLines = 1
            }
            header.addView(status, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            header.addView(pillButton("✕", dp(28)) { hideDock() })
            panel.addView(header)

            // Play + instrument cycle
            val transport = LinearLayout(context).apply {
                orientation = LinearLayout.HORIZONTAL
                setPadding(0, dp(8), 0, dp(4))
            }
            val play = pillButton(if (engine?.running == true) "❙❙" else "▶", dp(44), filled = true) {
                togglePlayback()
            }
            play.tag = "play"
            transport.addView(play, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            transport.addView(space(dp(6)))
            val instrument = pillButton("♪ ${music?.instruments?.get(music.melodyInstrument)?.title ?: "Piano"}", dp(44), filled = false) {
                music?.let {
                    it.melodyInstrument = (it.melodyInstrument + 1) % it.instruments.size
                }
                refreshDockLabels()
            }
            instrument.tag = "instrument"
            transport.addView(instrument, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            panel.addView(transport)

            // Tempo / volume steppers
            panel.addView(stepper("TEMPO", { music?.tempoBpm ?: 60 }, "+", "-") { music?.tempoBpm = it })
            panel.addView(stepper("VOLUME", { music?.volumePercent ?: 100 }, "+", "-") { music?.volumePercent = it })

            // Triggers: key, scroll paddles
            val triggers = LinearLayout(context).apply {
                orientation = LinearLayout.HORIZONTAL
                setPadding(0, dp(6), 0, 0)
            }
            triggers.addView(triggerPad("KEY", dp(52)) {
                music?.submit(MusicEngine.InputEvent(
                    "keyboard", "onset", "pad_key_overlay", "keyboard_activity",
                ))
                music?.submit(MusicEngine.InputEvent(
                    "keyboard", "release", "pad_key_overlay", "keyboard_activity",
                ))
            }, LinearLayout.LayoutParams(0, dp(52), 1f))
            triggers.addView(space(dp(6)))
            triggers.addView(triggerPad("▲", dp(52), repeatMillis = 300) {
                music?.submit(MusicEngine.InputEvent(
                    "scroll", "pulse", "scroll_up", "scroll_up",
                ))
            }, LinearLayout.LayoutParams(0, dp(52), 1f))
            triggers.addView(space(dp(6)))
            triggers.addView(triggerPad("▼", dp(52), repeatMillis = 300) {
                music?.submit(MusicEngine.InputEvent(
                    "scroll", "pulse", "scroll_down", "scroll_down",
                ))
            }, LinearLayout.LayoutParams(0, dp(52), 1f))
            panel.addView(triggers)

            return panel
        }

        private fun refreshDockLabels() {
            val music = engine ?: return
            val instrument = dock?.findViewWithTag<TextView?>("instrument")
            instrument?.text = "♪ ${music.instruments[music.melodyInstrument].title}"
        }

        private fun togglePlayback() {
            val music = engine ?: return
            if (music.running) music.stop() else music.start()
        }

        private fun stepper(
            label: String,
            read: () -> Int,
            plus: String,
            minus: String,
            write: (Int) -> Unit,
        ): View {
            val row = LinearLayout(context).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(0, dp(4), 0, dp(4))
            }
            row.addView(TextView(context).apply {
                text = label
                setTextColor(textMuted)
                textSize = 11f
            }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            val value = TextView(context).apply {
                setTextColor(accentColor)
                textSize = 13f
                typeface = android.graphics.Typeface.DEFAULT_BOLD
            }
            fun refresh() { value.text = "${read()}" }
            refresh()
            row.addView(value, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply { weight = 0.6f })
            row.addView(pillButton(plus, dp(30)) {
                write(read() + if (label == "TEMPO") 5 else 10)
                refresh()
            })
            row.addView(space(dp(4)))
            row.addView(pillButton(minus, dp(30)) {
                write(read() - if (label == "TEMPO") 5 else 10)
                refresh()
            })
            return row
        }

        private fun pillButton(
            title: String,
            size: Int,
            filled: Boolean = false,
            onClick: () -> Unit,
        ): TextView {
            return TextView(context).apply {
                text = title
                gravity = Gravity.CENTER
                textSize = if (size < 32) 14f else 16f
                setTextColor(if (filled) accentText else textPrimary)
                typeface = android.graphics.Typeface.DEFAULT_BOLD
                background = GradientDrawable().apply {
                    if (filled) setColor(accentColor) else setColor(panelHover)
                    cornerRadius = dp(12).toFloat()
                    if (!filled) setStroke(dp(1), borderColor)
                }
                setOnClickListener { onClick() }
                layoutParams = LinearLayout.LayoutParams(size, size)
            }
        }

        /** Press-and-hold trigger pad with press feedback and optional repeat. */
        @SuppressLint("ClickableViewAccessibility")
        private fun triggerPad(
            label: String,
            size: Int,
            repeatMillis: Long? = null,
            onPress: () -> Unit,
        ): View {
            val normal = GradientDrawable().apply {
                setColor(panelHover)
                cornerRadius = dp(12).toFloat()
                setStroke(dp(1), borderColor)
            }
            val pressed = GradientDrawable().apply {
                setColor(accentColor)
                cornerRadius = dp(12).toFloat()
            }
            val button = TextView(context).apply {
                text = label
                gravity = Gravity.CENTER
                setTextColor(textPrimary)
                textSize = 13f
                typeface = android.graphics.Typeface.DEFAULT_BOLD
                background = normal
            }
            val handler = android.os.Handler(android.os.Looper.getMainLooper())
            var repeat: Runnable? = null
            button.setOnTouchListener { view, event ->
                when (event.actionMasked) {
                    MotionEvent.ACTION_DOWN -> {
                        button.background = pressed
                        button.setTextColor(accentText)
                        onPress()
                        repeatMillis?.let { interval ->
                            val runnable = object : Runnable {
                                override fun run() {
                                    onPress()
                                    handler.postDelayed(this, interval)
                                }
                            }
                            repeat = runnable
                            handler.postDelayed(runnable, interval)
                        }
                        true
                    }
                    MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                        button.background = normal
                        button.setTextColor(textPrimary)
                        repeat?.let(handler::removeCallbacks)
                        repeat = null
                        true
                    }
                    else -> false
                }
            }
            return button
        }

        private fun space(width: Int): View = View(context).apply {
            layoutParams = LinearLayout.LayoutParams(width, 1)
        }

        private fun dp(value: Int): Int = context.dp(value)
    }

    /** Tap/drag disambiguation for the floating bubble. */
    private class DragAndTapListener(
        private val onTap: () -> Unit,
        private val onDrag: (Int, Int) -> Unit,
    ) : View.OnTouchListener {

        private var downX = 0f
        private var downY = 0f
        private var moved = false

        @SuppressLint("ClickableViewAccessibility")
        override fun onTouch(view: View, event: MotionEvent): Boolean {
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    downX = event.rawX
                    downY = event.rawY
                    moved = false
                    return true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = (event.rawX - downX).toInt()
                    val dy = (event.rawY - downY).toInt()
                    if (moved || dx * dx + dy * dy > 25 * 25) {
                        moved = true
                        onDrag(dx, dy)
                        downX = event.rawX
                        downY = event.rawY
                    }
                    return true
                }
                MotionEvent.ACTION_UP -> {
                    if (!moved) onTap()
                    return true
                }
                MotionEvent.ACTION_CANCEL -> return true
            }
            return false
        }
    }
}

fun Context.dp(value: Int): Int =
    (value * resources.displayMetrics.density).toInt()
