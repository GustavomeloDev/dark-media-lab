-- Esquema EXATO criado pela v0.1 (commit 49e7e5f, Base.metadata.create_all), extraído de sqlite_master.
-- Usado nos testes para simular um banco existente sem controle de versão. NÃO editar.
CREATE TABLE channels (
	id INTEGER NOT NULL, 
	slug VARCHAR(60) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	niche VARCHAR(200) NOT NULL, 
	editorial_goal TEXT NOT NULL, 
	guidelines TEXT NOT NULL, 
	keywords JSON NOT NULL, 
	news_queries JSON NOT NULL, 
	wiki_articles JSON NOT NULL, 
	requires_claim_classification BOOLEAN NOT NULL, 
	color VARCHAR(16) NOT NULL, 
	active BOOLEAN NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (slug)
);

CREATE TABLE run_logs (
	id INTEGER NOT NULL, 
	kind VARCHAR(40) NOT NULL, 
	started_at DATETIME NOT NULL, 
	finished_at DATETIME, 
	ok BOOLEAN NOT NULL, 
	detail TEXT NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE trend_signals (
	id INTEGER NOT NULL, 
	source VARCHAR(40) NOT NULL, 
	dedup_key VARCHAR(64) NOT NULL, 
	title VARCHAR(500) NOT NULL, 
	url VARCHAR(1000) NOT NULL, 
	summary TEXT NOT NULL, 
	metrics JSON NOT NULL, 
	published_at DATETIME, 
	fetched_at DATETIME NOT NULL, 
	channel_id INTEGER, 
	matched_keywords JSON NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (dedup_key), 
	FOREIGN KEY(channel_id) REFERENCES channels (id) ON DELETE SET NULL
);

CREATE TABLE opportunities (
	id INTEGER NOT NULL, 
	channel_id INTEGER NOT NULL, 
	subject VARCHAR(300) NOT NULL, 
	why_interest TEXT NOT NULL, 
	competition VARCHAR(20) NOT NULL, 
	growth_potential VARCHAR(20) NOT NULL, 
	urgency VARCHAR(20) NOT NULL, 
	angle TEXT NOT NULL, 
	suggested_title VARCHAR(300) NOT NULL, 
	hooks JSON NOT NULL, 
	format VARCHAR(40) NOT NULL, 
	series_potential TEXT NOT NULL, 
	s_interest INTEGER NOT NULL, 
	s_retention INTEGER NOT NULL, 
	s_share INTEGER NOT NULL, 
	s_originality INTEGER NOT NULL, 
	s_search INTEGER NOT NULL, 
	s_ease INTEGER NOT NULL, 
	score_total INTEGER NOT NULL, 
	evergreen BOOLEAN NOT NULL, 
	saturated BOOLEAN NOT NULL, 
	category VARCHAR(20) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(channel_id) REFERENCES channels (id) ON DELETE CASCADE
);

CREATE TABLE evidence (
	id INTEGER NOT NULL, 
	opportunity_id INTEGER NOT NULL, 
	source VARCHAR(40) NOT NULL, 
	url VARCHAR(1000) NOT NULL, 
	note TEXT NOT NULL, 
	metrics JSON NOT NULL, 
	captured_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(opportunity_id) REFERENCES opportunities (id) ON DELETE CASCADE
);

CREATE TABLE pautas (
	id INTEGER NOT NULL, 
	channel_id INTEGER NOT NULL, 
	opportunity_id INTEGER, 
	title VARCHAR(300) NOT NULL, 
	angle TEXT NOT NULL, 
	key_facts TEXT NOT NULL, 
	format VARCHAR(40) NOT NULL, 
	series VARCHAR(200) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	priority INTEGER NOT NULL, 
	notes TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(channel_id) REFERENCES channels (id) ON DELETE CASCADE, 
	FOREIGN KEY(opportunity_id) REFERENCES opportunities (id) ON DELETE SET NULL
);

CREATE TABLE sources (
	id INTEGER NOT NULL, 
	pauta_id INTEGER NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	url VARCHAR(1000) NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	note TEXT NOT NULL, 
	accessed_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(pauta_id) REFERENCES pautas (id) ON DELETE CASCADE
);

CREATE TABLE hooks (
	id INTEGER NOT NULL, 
	pauta_id INTEGER NOT NULL, 
	text TEXT NOT NULL, 
	structure VARCHAR(40) NOT NULL, 
	origin VARCHAR(20) NOT NULL, 
	r_clarity INTEGER, 
	r_curiosity INTEGER, 
	r_impact INTEGER, 
	r_originality INTEGER, 
	r_connection INTEGER, 
	r_coherence INTEGER, 
	lint_flags JSON NOT NULL, 
	selected BOOLEAN NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(pauta_id) REFERENCES pautas (id) ON DELETE CASCADE
);

CREATE TABLE scripts (
	id INTEGER NOT NULL, 
	pauta_id INTEGER NOT NULL, 
	duration_preset VARCHAR(20) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	alt_titles JSON NOT NULL, 
	hooks JSON NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	origin VARCHAR(20) NOT NULL, 
	cta TEXT NOT NULL, 
	description TEXT NOT NULL, 
	hashtags JSON NOT NULL, 
	pinned_comment TEXT NOT NULL, 
	music TEXT NOT NULL, 
	editing_notes TEXT NOT NULL, 
	words_per_second FLOAT NOT NULL, 
	approved_at DATETIME, 
	approved_by VARCHAR(120) NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(pauta_id) REFERENCES pautas (id) ON DELETE CASCADE
);

CREATE TABLE claims (
	id INTEGER NOT NULL, 
	pauta_id INTEGER NOT NULL, 
	text TEXT NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	verified BOOLEAN NOT NULL, 
	source_id INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(pauta_id) REFERENCES pautas (id) ON DELETE CASCADE, 
	FOREIGN KEY(source_id) REFERENCES sources (id) ON DELETE SET NULL
);

CREATE TABLE scenes (
	id INTEGER NOT NULL, 
	script_id INTEGER NOT NULL, 
	position INTEGER NOT NULL, 
	beat VARCHAR(60) NOT NULL, 
	narration TEXT NOT NULL, 
	on_screen_text TEXT NOT NULL, 
	retention_reason TEXT NOT NULL, 
	visual_description TEXT NOT NULL, 
	image_prompt TEXT NOT NULL, 
	video_prompt TEXT NOT NULL, 
	camera TEXT NOT NULL, 
	sfx TEXT NOT NULL, 
	transition VARCHAR(120) NOT NULL, 
	target_seconds FLOAT NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(script_id) REFERENCES scripts (id) ON DELETE CASCADE
);

CREATE TABLE calendar_entries (
	id INTEGER NOT NULL, 
	pauta_id INTEGER NOT NULL, 
	script_id INTEGER, 
	platform VARCHAR(30) NOT NULL, 
	scheduled_at DATETIME NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	platform_title VARCHAR(300) NOT NULL, 
	platform_caption TEXT NOT NULL, 
	published_url VARCHAR(1000) NOT NULL, 
	notes TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(pauta_id) REFERENCES pautas (id) ON DELETE CASCADE, 
	FOREIGN KEY(script_id) REFERENCES scripts (id) ON DELETE SET NULL
);

