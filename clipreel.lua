-- ClipReel: OBS script that keeps your clips up to date.
-- OBS Studio: Tools -> Scripts -> "+" -> pick this file.
-- On load (i.e. when OBS starts) runs clipreel_sync.py from this folder in the background.
-- On scene change and stream start runs clipreel_sync.py --game to refresh the channel's current category.
obs = obslua

local settings
local IS_WINDOWS = package.config:sub(1, 1) == "\\"

function script_description()
	return "<b>ClipReel</b>: downloads your channel's clips when OBS starts (clipreel_sync.py).<br>" ..
		"Log: sync.log next to this script."
end

local function run_py(args)
	local py = settings and obs.obs_data_get_string(settings, "python") or ""
	local script = script_path() .. "clipreel_sync.py"
	if IS_WINDOWS then
		if py == "" then py = "pythonw" end
		-- start /B returns immediately, OBS does not wait for the sync
		os.execute('start "" /B "' .. py .. '" "' .. script .. '"' .. (args or ""))
	else
		if py == "" then py = "python3" end
		os.execute('"' .. py .. '" "' .. script .. '"' .. (args or "") .. ' >/dev/null 2>&1 &')
	end
end

local function on_event(event)
	if event == obs.OBS_FRONTEND_EVENT_SCENE_CHANGED or event == obs.OBS_FRONTEND_EVENT_STREAMING_STARTED then
		run_py(" --game")
	end
end

function script_properties()
	local props = obs.obs_properties_create()
	obs.obs_properties_add_path(props, "python", "Python executable (empty = from PATH)", obs.OBS_PATH_FILE, "", nil)
	-- Opens twitch.tv/activate with the code already filled in: just click Authorize. Then the first sync starts.
	obs.obs_properties_add_button(props, "login", "Log in to Twitch", function()
		run_py(" --auth")
		return false
	end)
	obs.obs_properties_add_button(props, "sync_now", "Sync now", function()
		run_py("")
		return false
	end)
	return props
end

function script_update(s)
	settings = s
end

function script_load(s)
	settings = s
	run_py("")  -- also refreshes the category
	obs.obs_frontend_add_event_callback(on_event)
end
