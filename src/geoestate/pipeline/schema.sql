-- Cơ sở dữ liệu luôn dựng lại từ đầu trong một transaction, nên không cần migration.
CREATE EXTENSION IF NOT EXISTS vector;

DROP TABLE IF EXISTS
    build_info, listing_amenities, amenities, listings, projects, streets,
    ward_former_areas, former_areas, wards;

CREATE TABLE wards (
    id text PRIMARY KEY,
    name text NOT NULL,
    normalized_name text NOT NULL
);

CREATE TABLE former_areas (
    id int PRIMARY KEY,
    name text NOT NULL UNIQUE,
    normalized_name text NOT NULL,
    kind text NOT NULL
);

CREATE TABLE ward_former_areas (
    ward_id text REFERENCES wards,
    former_area_id int REFERENCES former_areas,
    PRIMARY KEY (ward_id, former_area_id)
);

CREATE TABLE streets (
    id int PRIMARY KEY,
    ward_id text NOT NULL REFERENCES wards,
    name text NOT NULL,
    normalized_name text NOT NULL,
    UNIQUE (ward_id, normalized_name)
);

CREATE TABLE projects (
    id int PRIMARY KEY,
    name text NOT NULL,
    normalized_name text NOT NULL,
    source_url text NOT NULL UNIQUE
);

CREATE TABLE listings (
    id bigint PRIMARY KEY,
    title text NOT NULL,
    description text NOT NULL,
    source_url text NOT NULL,
    property_type text NOT NULL,
    price_billion numeric CHECK (price_billion > 0),
    area_m2 numeric CHECK (area_m2 > 0),
    bedrooms int,
    bathrooms int,
    floors int,
    frontage_m numeric,
    road_width_m numeric,
    legal_status text,
    furnishing text,
    house_direction text,
    balcony_direction text,
    features text[] NOT NULL,
    address text NOT NULL,
    ward_id text REFERENCES wards,
    former_area_id int REFERENCES former_areas,
    street_id int REFERENCES streets,
    project_id int REFERENCES projects,
    latitude double precision,
    longitude double precision,
    location_cluster text,
    image_urls text[] NOT NULL,
    posted_on date NOT NULL,
    expires_on date,
    quality_flags text[] NOT NULL,
    duplicate_of bigint REFERENCES listings DEFERRABLE INITIALLY DEFERRED,
    search_text text NOT NULL,
    search_vector tsvector NOT NULL,
    embedding vector(1024),
    CHECK ((latitude IS NULL) = (longitude IS NULL)),
    CHECK (ward_id IS NOT NULL OR 'ward_missing' = ANY (quality_flags)),
    CHECK (embedding IS NOT NULL OR duplicate_of IS NOT NULL)
);

CREATE TABLE amenities (
    id text PRIMARY KEY,
    category text NOT NULL,
    name text,
    normalized_name text,
    address text,
    latitude double precision NOT NULL,
    longitude double precision NOT NULL
);

CREATE TABLE listing_amenities (
    listing_id bigint REFERENCES listings,
    amenity_id text REFERENCES amenities,
    rank int NOT NULL CHECK (rank BETWEEN 1 AND 5),
    straight_km double precision NOT NULL,
    driving_km double precision,
    driving_minutes double precision,
    PRIMARY KEY (listing_id, amenity_id)
);

CREATE TABLE build_info (
    data_date date NOT NULL,
    built_at timestamptz NOT NULL DEFAULT now(),
    input_hash text NOT NULL,
    embedding_model text NOT NULL,
    row_counts jsonb NOT NULL
);

CREATE INDEX ON listings USING gin (search_vector);
CREATE INDEX ON listings (ward_id);
CREATE INDEX ON listings (project_id);
CREATE INDEX ON listing_amenities (amenity_id);
