package org.ragbaar.hci

import android.annotation.SuppressLint
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Rect
import android.graphics.Typeface

import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.FrameLayout
import android.widget.GridLayout
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.Space
import android.widget.Spinner
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import kotlin.math.hypot

/**
 * RagbaarHCI control room: start the floating overlay playback, tweak tempo,
 * volume, and instruments, and practice on the trigger pads.
 *
 * The music itself runs in [MusicService] with a draggable floating orb
 * (expandable dock) that stays on top of every app — the Android version of
 * the desktop overlay.
 */
class MainActivity : AppCompatActivity() {

    private var statusText: TextView? = null
    private var statusDot: View? = null
    private var playButton: TextView? = null
    private var tempoValue: TextView? = null
    private var volumeValue: TextView? = null
    private val mainHandler = Handler(Looper.getMainLooper())

    private val windowColor = MusicService.windowColor
    private val panelColor = MusicService.panelColor
    private val panelHover = MusicService.panelHover
    private val borderColor = MusicService.borderColor
    private val accentColor = MusicService.accentColor
    private val accentText = MusicService.accentText
    private val textPrimary = MusicService.textPrimary
    private val textMuted = MusicService.textMuted

    private val engine: MusicEngine?
        get() = MusicService.engine

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        ensureServiceStarted()
        setContentView(buildContent())
        // Live status from the shared engine (service owns it); the first
        // status arrives once the service finished creating the engine.
        mainHandler.postDelayed({
            engine?.addStatusListener { message, active ->
                runOnUiThread {
                    statusText?.text = message
                    statusDot?.setBackgroundColor(if (active) accentColor else textMuted)
                    playButton?.text = if (active) "❙❙  PAUSE" else "▶  START MUSIC"
                }
            }
        }, 400)
        refreshStatus()
    }

    override fun onResume() {
        super.onResume()
        refreshStatus()
    }

    override fun onDestroy() {
        super.onDestroy()
        // The service and overlay keep running independently of the activity.
    }

    private fun ensureServiceStarted() {
        val intent = Intent(this, MusicService::class.java)
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(intent) else startService(intent)
    }

    // ── Content ─────────────────────────────────────────────────────────────

    @SuppressLint("ClickableViewAccessibility")
    private fun buildContent(): View {
        val root = ScrollView(this).apply {
            setBackgroundColor(windowColor)
            isFillViewport = true
        }
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(26), dp(20), dp(30))
        }

        content.addView(headerRow())
        content.addView(sectionSpacer())

        content.addView(overlayPermissionCard())
        content.addView(transportCard())
        content.addView(sectionSpacer())
        content.addView(instrumentsCard())
        content.addView(sectionSpacer())
        content.addView(movementCard())
        content.addView(sectionSpacer())
        content.addView(keysCard())
        content.addView(sectionSpacer())
        content.addView(scrollCard())

        root.addView(content)
        return root
    }

    private fun headerRow(): View {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val title = TextView(this).apply {
            text = "RAGBAARHCI"
            setTextColor(textPrimary)
            textSize = 22f
            letterSpacing = 0.12f
            typeface = Typeface.DEFAULT_BOLD
        }
        row.addView(title, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))

        statusDot = View(this).apply {
            background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(textMuted) }
            layoutParams = LinearLayout.LayoutParams(dp(10), dp(10)).apply { marginEnd = dp(8) }
        }
        row.addView(statusDot)
        statusText = TextView(this).apply {
            text = "Loading…"
            setTextColor(textMuted)
            textSize = 12f
            maxLines = 2
        }
        row.addView(statusText)
        return row
    }

    // ── Overlay permission + transport ─────────────────────────────────────

    private fun overlayPermissionCard(): View {
        val card = panel()
        val title = TextView(this).apply {
            text = "FLOATING OVERLAY"
            setTextColor(accentColor)
            textSize = 11f
            letterSpacing = 0.15f
            typeface = Typeface.DEFAULT_BOLD
        }
        card.addView(title)
        val explanation = TextView(this).apply {
            text = "RagbaarHCI plays over your other apps from a floating orb — like the desktop overlay. Allow “Display over other apps” once to enable it."
            setTextColor(textMuted)
            textSize = 11f
            setPadding(0, dp(6), 0, dp(10))
        }
        card.addView(explanation)

        val enabled = Settings.canDrawOverlays(this)
        val label = if (enabled) "Overlay active ✓" else "Enable floating overlay"
        val button = filledPill(label) {
            if (Settings.canDrawOverlays(this@MainActivity)) {
                (it as TextView).text = "Overlay active ✓"
            } else {
                startActivity(
                    Intent(
                        Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                        Uri.parse("package:$packageName"),
                    ),
                )
            }
        }
        if (enabled) button.alpha = 0.6f
        card.addView(button)
        return card
    }

    private fun transportCard(): View {
        val card = panel()
        playButton = filledPill("▶  START MUSIC") { togglePlayback() }.apply {
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(52),
            )
        }
        card.addView(playButton)
        card.addView(controlSpacer())

        card.addView(labeledSlider("TEMPO", MusicEngine.MIN_TEMPO, MusicEngine.MAX_TEMPO) { progress, _ ->
            engine?.tempoBpm = progress
            tempoValue?.text = "$progress BPM"
        })
        card.addView(controlSpacer())
        card.addView(labeledSlider("VOLUME", 0, 100) { progress, _ ->
            engine?.volumePercent = progress
            volumeValue?.text = "$progress%"
        })
        return card
    }

    private fun togglePlayback() {
        val music = engine ?: return
        if (music.running) music.stop() else music.start()
        refreshStatus()
    }

    private fun refreshStatus() {
        val music = engine
        val running = music?.running == true
        playButton?.text = if (running) "❙❙  PAUSE" else "▶  START MUSIC"
        statusDot?.setBackgroundColor(if (running) accentColor else textMuted)
        music?.let {
            tempoValue?.text = "${it.tempoBpm} BPM"
            volumeValue?.text = "${it.volumePercent}%"
        }
    }

    private fun labeledSlider(
        title: String,
        min: Int,
        max: Int,
        onProgress: (Int, Boolean) -> Unit,
    ): View {
        val row = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val header = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        header.addView(TextView(this).apply {
            text = title
            setTextColor(textMuted)
            textSize = 11f
            letterSpacing = 0.1f
        }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        val value = TextView(this).apply {
            setTextColor(accentColor)
            textSize = 13f
            typeface = Typeface.DEFAULT_BOLD
        }
        if (title == "TEMPO") {
            value.text = "${engine?.tempoBpm ?: MusicEngine.DEFAULT_TEMPO} BPM"
            tempoValue = value
        } else {
            value.text = "${engine?.volumePercent ?: 100}%"
            volumeValue = value
        }
        header.addView(value)
        row.addView(header)

        val seek = SeekBar(this).apply {
            setMin(min)
            this.max = max
            progress = engine?.tempoBpm ?: MusicEngine.DEFAULT_TEMPO
            if (title == "VOLUME") progress = engine?.volumePercent ?: 100
            thumbTintList = ColorStateList.valueOf(accentColor)
            progressTintList = ColorStateList.valueOf(accentColor)
            backgroundTintList = ColorStateList.valueOf(borderColor)
            setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                override fun onProgressChanged(bar: SeekBar?, progress: Int, fromUser: Boolean) =
                    onProgress(progress, fromUser)
                override fun onStartTrackingTouch(bar: SeekBar?) {}
                override fun onStopTrackingTouch(bar: SeekBar?) {}
            })
        }
        row.addView(seek)
        return row
    }

    // ── Instruments ─────────────────────────────────────────────────────────

    private fun instrumentsCard(): View {
        val card = panel()
        card.addView(sectionTitle("INSTRUMENTS"))
        card.addView(controlSpacer())

        val titles = engine?.instruments?.map { it.title }
            ?: MusicEngine.DEFAULT_INSTRUMENT_TITLES
        val melody = instrumentSpinner(titles, engine?.melodyInstrument ?: 0) { position ->
            engine?.melodyInstrument = position
        }
        card.addView(fieldLabel("Melody"))
        card.addView(melody)

        val accompaniment = instrumentSpinner(titles, engine?.accompanimentInstrument ?: 5) { position ->
            engine?.accompanimentInstrument = position
        }
        card.addView(controlSpacer())
        card.addView(fieldLabel("Accompaniment"))
        card.addView(accompaniment)
        return card
    }

    private fun instrumentSpinner(
        titles: List<String>,
        initial: Int,
        onSelected: (Int) -> Unit,
    ): Spinner = Spinner(this).apply {
        adapter = ArrayAdapter(
            this@MainActivity,
            android.R.layout.simple_spinner_dropdown_item,
            titles,
        )
        background = GradientDrawable().apply {
            setColor(panelHover)
            cornerRadius = dp(10).toFloat()
            setStroke(dp(1), borderColor)
        }
        setPadding(dp(12), dp(10), dp(12), dp(10))
        setSelection(initial.coerceIn(0, titles.size - 1))
        onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(
                parent: AdapterView<*>?, view: View?, position: Int, id: Long,
            ) {
                (view as? TextView)?.setTextColor(textPrimary)
                onSelected(position)
            }
            override fun onNothingSelected(parent: AdapterView<*>?) {}
        }
    }

    // ── Movement rose ──────────────────────────────────────────────────────

    @SuppressLint("ClickableViewAccessibility")
    private fun movementCard(): View {
        val card = panel()
        card.addView(sectionTitle("MOVEMENT / GESTURE"))
        card.addView(TextView(this).apply {
            text = "Drag from the centre — each direction becomes melody, like a mouse gesture."
            setTextColor(textMuted)
            textSize = 11f
            setPadding(0, 0, 0, dp(6))
        })

        val rose = FrameLayout(this).apply {
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(220),
            )
        }
        val pad = View(this).apply {
            background = GradientDrawable().apply {
                setColor(Color.parseColor("#141C26"))
                cornerRadius = dp(16).toFloat()
                setStroke(dp(1), borderColor)
            }
            layoutParams = FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT,
            )
        }
        rose.addView(pad)

        val rows = listOf(
            listOf("NW", "N", "NE"),
            listOf("W", "•", "E"),
            listOf("SW", "S", "SE"),
        )
        val cells = mutableListOf<TextView>()
        val grid = GridLayout(this).apply {
            rowCount = 3
            columnCount = 3
            layoutParams = FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT,
            ).apply { setMargins(dp(18), dp(18), dp(18), dp(18)) }
        }
        for (row in 0 until 3) {
            for (column in 0 until 3) {
                val label = rows[row][column]
                val cell = TextView(this).apply {
                    text = label
                    gravity = Gravity.CENTER
                    setTextColor(if (label == "•") textMuted else textPrimary)
                    textSize = 13f
                    typeface = Typeface.DEFAULT_BOLD
                }
                cells.add(cell)
                grid.addView(cell, GridLayout.LayoutParams().apply {
                    width = 0
                    height = 0
                    columnSpec = GridLayout.spec(column, 1f)
                    rowSpec = GridLayout.spec(row, 1f)
                })
            }
        }
        rose.addView(grid)

        var pointerId = -1
        rose.setOnTouchListener { _, motionEvent ->
            when (motionEvent.actionMasked) {
                MotionEvent.ACTION_DOWN, MotionEvent.ACTION_POINTER_DOWN -> {
                    pointerId = motionEvent.getPointerId(motionEvent.actionIndex)
                    movementDown(motionEvent)
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    if (motionEvent.findPointerIndex(pointerId) >= 0) {
                        movementMove(motionEvent, cells)
                    }
                    true
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                    movementUp(cells)
                    true
                }
                else -> false
            }
        }
        card.addView(rose)
        return card
    }

    private var movementActive = false
    private var movementSampleX = 0f
    private var movementSampleY = 0f
    private var lastDirection = -1
    private var lastDirectionAt = 0L

    private fun movementDown(event: MotionEvent) {
        movementActive = false
        movementSampleX = event.x
        movementSampleY = event.y
    }

    private fun movementMove(event: MotionEvent, cells: List<TextView>) {
        val dx = event.x - movementSampleX
        val dy = event.y - movementSampleY
        if (hypot(dx, dy) < 24f) return
        val direction = MusicEngine.directionBucket(dx, dy)
        val now = android.os.SystemClock.elapsedRealtime()
        highlightDirection(cells, direction)
        if (direction != lastDirection) {
            lastDirection = direction
            lastDirectionAt = now
            movementActive = true
            movementSampleX = event.x
            movementSampleY = event.y
            submitMovement("onset", direction)
        } else if (now - lastDirectionAt > 400) {
            lastDirectionAt = now
            submitMovement("hold", direction)
        }
    }

    private fun movementUp(cells: List<TextView>) {
        highlightDirection(cells, -1)
        if (movementActive && lastDirection >= 0) submitMovement("release", lastDirection)
        movementActive = false
        lastDirection = -1
    }

    private fun submitMovement(action: String, direction: Int) {
        engine?.submit(MusicEngine.InputEvent(
            "mouse_move", action, "mouse_move",
            "mousemove_" + MusicEngine.DIRECTIONS[direction],
        ))
    }

    private fun highlightDirection(cells: List<TextView>, direction: Int) {
        // Grid order: NW, N, NE, W, •, E, SW, S, SE
        val cellIndex = when (if (direction >= 0) MusicEngine.DIRECTIONS[direction] else "") {
            "NW" -> 0
            "N" -> 1
            "NE" -> 2
            "W" -> 3
            "E" -> 5
            "SW" -> 6
            "S" -> 7
            "SE" -> 8
            else -> -1
        }
        cells.forEachIndexed { position, cell ->
            if (position == cellIndex) {
                cell.setTextColor(accentColor)
                cell.background = GradientDrawable().apply {
                    setColor(Color.parseColor("#2A4A3C"))
                    cornerRadius = dp(10).toFloat()
                }
            } else if (position != 4) {
                cell.setTextColor(textPrimary)
                cell.background = null
            }
        }
    }

    // ── Keys ────────────────────────────────────────────────────────────────

    private fun keysCard(): View {
        val card = panel()
        card.addView(sectionTitle("KEYS"))
        card.addView(controlSpacer())

        val scroller = HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false }
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        for (index in 1..KEY_COUNT) {
            val key = pressPad(
                "KEY $index",
                onPress = {
                    engine?.submit(MusicEngine.InputEvent(
                        "keyboard", "onset", "pad_key_$index", "keyboard_activity",
                    ))
                },
                onRelease = {
                    engine?.submit(MusicEngine.InputEvent(
                        "keyboard", "release", "pad_key_$index", "keyboard_activity",
                    ))
                },
            )
            row.addView(key, LinearLayout.LayoutParams(dp(86), dp(46)).apply {
                marginEnd = dp(8)
            })
        }
        scroller.addView(row)
        card.addView(scroller)
        return card
    }

    // ── Scroll paddles ─────────────────────────────────────────────────────

    private fun scrollCard(): View {
        val card = panel()
        card.addView(sectionTitle("SCROLL"))
        card.addView(controlSpacer())

        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        for ((label, direction) in listOf("SCROLL ▲" to "up", "SCROLL ▼" to "down")) {
            val paddle = pressPad(
                label,
                repeatMillis = 280,
                onPress = {
                    engine?.submit(MusicEngine.InputEvent(
                        "scroll", "pulse", "scroll_$direction", "scroll_$direction",
                    ))
                },
            )
            row.addView(paddle, LinearLayout.LayoutParams(0, dp(48)).apply { weight = 1f })
            row.addView(spaceView(dp(8)))
        }
        row.removeViewAt(row.childCount - 1)
        card.addView(row)
        return card
    }

    // ── Shared widgets ─────────────────────────────────────────────────────

    private fun panel(): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(16), dp(14), dp(16), dp(14))
        background = GradientDrawable().apply {
            setColor(panelColor)
            cornerRadius = dp(14).toFloat()
            setStroke(dp(1), borderColor)
        }
        layoutParams = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT,
        )
    }

    private fun sectionTitle(title: String): TextView = TextView(this).apply {
        text = title
        setTextColor(accentColor)
        textSize = 11f
        letterSpacing = 0.15f
        typeface = Typeface.DEFAULT_BOLD
    }

    private fun fieldLabel(title: String): TextView = TextView(this).apply {
        text = title
        setTextColor(textMuted)
        textSize = 11f
        setPadding(0, 0, 0, dp(4))
    }

    private fun filledPill(title: String, onClick: (View) -> Unit): TextView =
        TextView(this).apply {
            text = title
            gravity = Gravity.CENTER
            textSize = 15f
            letterSpacing = 0.05f
            setTextColor(accentText)
            typeface = Typeface.DEFAULT_BOLD
            background = ripple(
                GradientDrawable().apply {
                    setColor(accentColor)
                    cornerRadius = dp(12).toFloat()
                },
                Color.parseColor("#33FFFFFF"),
            )
            setOnClickListener { onClick(this) }
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(48),
            )
        }

    /** Press-and-hold pad with visual pressed feedback and optional repeat. */
    @SuppressLint("ClickableViewAccessibility")
    private fun pressPad(
        label: String,
        repeatMillis: Long? = null,
        onPress: () -> Unit,
        onRelease: (() -> Unit)? = null,
    ): TextView {
        val normal = GradientDrawable().apply {
            setColor(panelHover)
            cornerRadius = dp(12).toFloat()
            setStroke(dp(1), borderColor)
        }
        val pressed = GradientDrawable().apply {
            setColor(accentColor)
            cornerRadius = dp(12).toFloat()
        }
        return TextView(this).apply {
            text = label
            gravity = Gravity.CENTER
            setTextColor(textPrimary)
            textSize = 12f
            typeface = Typeface.DEFAULT_BOLD
            background = ripple(normal, Color.parseColor("#22FFFFFF"))
            setOnTouchListener(object : View.OnTouchListener {
                private val handler = Handler(Looper.getMainLooper())
                private var repeat: Runnable? = null

                override fun onTouch(view: View, event: MotionEvent): Boolean {
                    when (event.actionMasked) {
                        MotionEvent.ACTION_DOWN -> {
                            background = pressed
                            setTextColor(accentText)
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
                            return true
                        }
                        MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                            background = ripple(normal, Color.parseColor("#22FFFFFF"))
                            setTextColor(textPrimary)
                            repeat?.let(handler::removeCallbacks)
                            repeat = null
                            onRelease?.invoke()
                            return true
                        }
                    }
                    return false
                }
            })
        }
    }

    private fun ripple(background: GradientDrawable, color: Int): RippleDrawable =
        RippleDrawable(ColorStateList.valueOf(color), background, null)

    private fun spaceView(width: Int): View = Space(this).apply {
        layoutParams = LinearLayout.LayoutParams(width, 1)
    }

    private fun sectionSpacer(): View = Space(this).apply {
        layoutParams = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, dp(14),
        )
    }

    private fun controlSpacer(): View = Space(this).apply {
        layoutParams = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, dp(10),
        )
    }

    companion object {
        const val KEY_COUNT = 6
    }
}
