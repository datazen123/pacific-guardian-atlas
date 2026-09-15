-- Source-specific tables for each data pipeline

-- JMA XML feed ingestion log
CREATE TABLE IF NOT EXISTS pg_atlas.jma_feed_log (
  id SERIAL PRIMARY KEY,
  feed_timestamp TIMESTAMP NOT NULL,
  event_count INTEGER,
  last_fetch TIMESTAMP,
  status VARCHAR(50),
  error_message TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- NIED Hi-net waveform index
CREATE TABLE IF NOT EXISTS pg_atlas.nied_waveforms (
  id SERIAL PRIMARY KEY,
  waveform_id VARCHAR(255) UNIQUE NOT NULL,
  event_id INTEGER REFERENCES pg_atlas.events(id),
  station_code VARCHAR(50),
  network_code VARCHAR(10),
  channel VARCHAR(10),
  sample_rate DECIMAL(10, 2),
  duration_seconds INTEGER,
  file_url TEXT,
  data_url TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- NIED station metadata
CREATE TABLE IF NOT EXISTS pg_atlas.nied_stations (
  id SERIAL PRIMARY KEY,
  station_id VARCHAR(50) UNIQUE NOT NULL,
  station_name VARCHAR(255),
  station_name_ja VARCHAR(255),
  network VARCHAR(20),
  latitude DECIMAL(10, 6),
  longitude DECIMAL(10, 6),
  elevation_m DECIMAL(10, 2),
  location_geom GEOMETRY(Point, 4326),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_station_location ON pg_atlas.nied_stations USING GIST(location_geom);

-- J-SHIS hazard layers metadata
CREATE TABLE IF NOT EXISTS pg_atlas.hazard_layers (
  id SERIAL PRIMARY KEY,
  layer_id VARCHAR(255) UNIQUE NOT NULL,
  layer_name VARCHAR(255),
  hazard_type VARCHAR(50), -- 'seismic_hazard', 'liquefaction', 'amplification', 'fault_geometry'
  resolution VARCHAR(50),
  layer_url TEXT,
  wms_url TEXT,
  geojson_url TEXT,
  layer_geom GEOMETRY(Polygon, 4326),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- MLIT infrastructure data
CREATE TABLE IF NOT EXISTS pg_atlas.infrastructure (
  id SERIAL PRIMARY KEY,
  infrastructure_id VARCHAR(255) UNIQUE NOT NULL,
  infrastructure_type VARCHAR(50), -- 'road', 'bridge', 'river_gauge', 'port'
  name VARCHAR(255),
  name_ja VARCHAR(255),
  location_geom GEOMETRY(Point, 4326),
  status VARCHAR(50), -- 'operational', 'closed', 'partial'
  status_timestamp TIMESTAMP,
  event_id INTEGER REFERENCES pg_atlas.events(id),
  metadata JSONB,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_infrastructure_geom ON pg_atlas.infrastructure USING GIST(location_geom);
CREATE INDEX idx_infrastructure_type ON pg_atlas.infrastructure(infrastructure_type);

-- Research papers (J-STAGE, CiNii)
CREATE TABLE IF NOT EXISTS pg_atlas.research_papers (
  id SERIAL PRIMARY KEY,
  paper_id VARCHAR(255) UNIQUE NOT NULL,
  title VARCHAR(500),
  title_ja VARCHAR(500),
  authors JSONB,
  affiliations JSONB,
  doi VARCHAR(100),
  journal VARCHAR(255),
  publication_date DATE,
  keywords JSONB,
  abstract TEXT,
  source_url TEXT,
  pdf_url TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_papers_date ON pg_atlas.research_papers(publication_date DESC);
