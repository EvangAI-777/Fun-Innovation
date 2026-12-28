-- Notes show Markdown, and nothing gets around the text filter with it
start()
local Config = config()
local function is(text, wanted)
	local got = Config.markdown(text, 18)
	check(got == wanted, string.gsub(text, "\n", "|") .. (if got == wanted then "" else " became " .. got .. " instead of " .. wanted))
end
is("plain", "plain")
is("a **b c** d", "a <b>b c</b> d")
is("*x* and __y__", "<i>x</i> and <b>y</b>")
is("***both***", "<b><i>both</i></b>")
is("**a *b* c**", "<b>a <i>b</i> c</b>")
is("**a *b** c*", "<b>a *b</b> c*")
is("~~no~~!", "<s>no</s>!")
is("`**raw**` ok", '<font face="RobotoMono">**raw**</font> ok')
is("2 * 3 * 4", "2 * 3 * 4")
is("snake_case_name", "snake_case_name")
is("# Big\n### Small", '<font size="26"><b>Big</b></font>\n<font size="22"><b>Small</b></font>')
is("#nope", "#nope")
is("- a\n* **b**\n- [ ] c\n- [x] d", "• a\n• <b>b</b>\n☐ c\n☑ d")
is("> said *she*", "│ <i>said <i>she</i></i>")
is("<b>hi</b> & bye", "&lt;b&gt;hi&lt;/b&gt; &amp; bye")
is("see [this](http://x.y)!", "see <u>this</u>!")
is("```\na **b**\n```", '<font face="RobotoMono">a **b**</font>')
is("---", string.rep("─", 16))
is("å**ä**ö", "å**ä**ö")

-- Mixed-up texts: tags close in order, and no word comes out in one piece that the filter only saw in pieces
math.randomseed(1)
local pieces = { "b", "ad", "**", "*", "__", "_", "~~", "`", "[", "](u)", " ", "\n", "<b>", ")", "å", "#", "-", ">" }
local open, sneaked = 0, 0
for _ = 1, 20000 do
	local text = ""
	for _ = 1, math.random(2, 9) do text ..= pieces[math.random(#pieces)] end
	local got = Config.markdown(text, 18)
	local tags, inOrder = {}, true
	for slash, tag in string.gmatch(got, "<(/?)(%a+)[^>]*>") do
		if slash == "" then table.insert(tags, tag) elseif table.remove(tags) ~= tag then inOrder = false end
	end
	if not inOrder or #tags > 0 then open += 1 end
	if string.find(string.gsub(got, "<[^>]*>", ""), "bad") and not string.find(text, "bad") then sneaked += 1 end
end
check(open == 0, "every tag closes, in order")
check(sneaked == 0, "no word appears that the filter didn't see")
check(utf8.len((string.gsub(Config.signText(string.rep("å", 400)), "%.%.%.", ""))) == 250, "a long text is cut between characters")
