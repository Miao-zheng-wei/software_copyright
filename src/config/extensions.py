from pydantic import Field
from pydantic_settings import BaseSettings


class AIModelConfig(BaseSettings):
    """Configuration settings for llm model configs"""

    MODEL_CONFIG_YAML_PATH: str = Field(
        default="models.yaml",
        description="YAML file path, default models.yaml in project folder"
    )


class ToolConfig(BaseSettings):
    """Configuration settings for llm tool"""
    MCP_CONFIG_JSON_PATH: str = Field(
        default="mcp.json",
        description="JSON file path, default mcp.json in project folder"
    )
    MCP_INIT_TIMEOUT: int = Field(
        default=10,
        description="Timeout in seconds for MCP server initialization (default: 10)"
    )



class PDFKitConfig(BaseSettings):
    """Configuration settings for PDFkit"""
    WKHTMLTOPDF_PATH: str = Field(
        default="wkhtmltopdf",
        description="Wkhtmltopdf abs path or command name"
    )
    WKHTMLTOPDF_OUTPUT_FOLDER: str = Field(
        default="./output/pdf",
        description="Output pdf folder"
    )
    MATHJAX_PATH: str = Field(
        default="",
        description="Mathjax abs path (empty if not needed)"
    )


class ExtensionConfig(AIModelConfig, ToolConfig, PDFKitConfig):
    """Configuration for external API integrations and tools."""
    pass





