# Graph Representation

## Data Source 

### Location

Data is stored in black-tower-en_scenes.xlsx

### Table structure

The table in the Excel file has the following columns:
- Column A. Scene ID: A unique identifier for each scene in the game.
- Column B. Scene Description: A description of the scene.
- Column C. Connected Scenes: A list of Scene IDs that are directly connected to this scene (i.e

## Python program

You need to create a Python program that reads the Excel file, extracts the scene information, and builds a graph representation of the scenes and their connections.
For graph representation, use Apache ECharts. Name it as "refresh_visualization_graph.py". You should be able to run this program whenever you want to refresh the relationship between database objects and consumers.
The program should generate an INDEX.html file and all required JS and CSS files to provide the visualization. The folder for these files is "visualization/graph".

## Details of the visualization

The title of each node is Scene ID. If a user clicks on a node, "Scene Description" of the scene should be displayed in a popup window.
Relationships between scenes should be represented as edges connecting the nodes.
Font color is white.
If a node description means game over, the node should be colored black. If a node description means victory, the node should be colored green. Otherwise, the node should be colored blue.
The background of the graph should be light gray.
