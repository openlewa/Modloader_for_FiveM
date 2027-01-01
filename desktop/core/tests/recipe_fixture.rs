use olfw_core::recipe::parse_recipe_yaml;
use olfw_core::types::ResourceSource;

#[test]
fn parses_sample_recipe_fixture() {
    let yaml = include_str!("fixtures/sample_recipe.yaml");
    let result = parse_recipe_yaml(yaml).expect("fixture should parse");
    assert_eq!(result.recipe_name.as_deref(), Some("Sample OLFW Recipe"));
    assert_eq!(result.resources.len(), 3);

    let ox = result
        .resources
        .iter()
        .find(|r| r.name == "ox_lib")
        .expect("ox_lib");
    match &ox.source {
        ResourceSource::DownloadFile {
            unzipped,
            release_tag,
            ..
        } => {
            assert!(*unzipped);
            assert_eq!(release_tag.as_deref(), Some("v3.29.0"));
        }
        _ => panic!("ox_lib should be DownloadFile"),
    }
}
