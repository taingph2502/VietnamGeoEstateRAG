// Kiểu dữ liệu của API, sinh từ openapi.json bằng `npm run types`.
import type { components } from "./schema";

type Schemas = components["schemas"];
export type SearchResponse = Schemas["SearchOut"];
export type Condition = Schemas["ConditionOut"];
export type Result = Schemas["ResultOut"];
export type Listing = Schemas["ListingOut"];
export type Detail = Schemas["DetailOut"];
export type Related = Schemas["RelatedOut"];
export type Graph = Schemas["GraphPicture"];
export type FilterOptions = Schemas["FiltersOut"];
export type Provider = Schemas["ProviderOut"];
export type Option = Schemas["OptionOut"];
export type ApiProblem = Schemas["ErrorOut"];
