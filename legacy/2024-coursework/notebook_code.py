# 2024 MSc coursework notebook: code and notes in their original order (outputs left out).
# "# %% In [n]:" markers carry the original execution counts.
#
# Not part of CropCast and not run or tested. See README.md in this folder for what each
# part did wrong, and docs/POSTMORTEM.md for how CropCast fixes it.

# %% [markdown]
# Installing Libraries


# %% In [4]:
!pip install tensorflow

# %% [markdown]
# Importing Libraries


# %% In [5]:
import os
import pandas as pd
import numpy as np
from scipy import stats
import matplotlib.pyplot as plt
import tensorflow as tf
import warnings

from sklearn.metrics import r2_score
from sklearn.metrics import mean_absolute_error
from sklearn.metrics import mean_squared_error
from sklearn.neural_network import MLPRegressor
from sklearn.impute import KNNImputer
from collections import OrderedDict
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Dense, InputLayer
from tensorflow.keras.callbacks import EarlyStopping
from tensorflow.keras.layers import Dense, Dropout
from tensorflow.keras.optimizers import Adam
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from keras.callbacks import EarlyStopping, ReduceLROnPlateau

# %% [markdown]
# Processing the Data


# %% [markdown]
# Consumer Prices Indicators


# %% In [7]:
CPfile = "Consumer prices indicators - FAOSTAT_data_en_2-22-2024.csv"

CPdf = pd.read_csv(CPfile)
CPdf

# %% In [8]:
CPitems = []

for item in CPdf['Item']:
  if item not in CPitems:
    CPitems.append(item)

CPcountry = []

for cont in CPdf['Area']:
  if cont not in CPcountry:
    CPcountry.append(cont)

# %% In [9]:
import numpy as np

CPcountrydf = CPdf.loc[CPdf['Area'] == CPcountry[0]].copy()
CPitem1df = CPcountrydf[CPcountrydf['Item'] == CPitems[0]]
CPitem2df = CPcountrydf[CPcountrydf['Item'] == CPitems[1]]
years = CPitem1df['Year'].tolist()
year = (list(set(years)))
CPcountryData = {'Country' : [CPcountry[0] for k in range(0,24)],
                 'Year' : [2000+k for k in range(0,24)]}
cData = pd.DataFrame(CPcountryData)
val1 = []
val2 = []

for i in range(0,len(year)):
  value1Data = CPitem1df[CPitem1df['Year'] == year[i]]
  val1.append(round(np.sum(value1Data['Value'])))
  value2Data = CPitem2df[CPitem2df['Year'] == year[i]]
  val2.append(round(np.sum(value2Data['Value'])))

valData = {'Year' : year,
           'Consumer Prices' : val1,
          'Food Price Inflation' : val2 }

vData = pd.DataFrame(valData)
CPData = pd.merge(cData, vData, on='Year', how='left')

for j in range(1,len(CPcountry)):
  CPcountrydf = CPdf.loc[CPdf['Area'] == CPcountry[j]].copy()
  CPitem1df = CPcountrydf[CPcountrydf['Item'] == CPitems[0]]
  CPitem2df = CPcountrydf[CPcountrydf['Item'] == CPitems[1]]
  years = CPitem1df['Year'].tolist()
  year = (list(set(years)))

  CPcountryData = {'Country' : [CPcountry[j] for k in range(0,24)],
                 'Year' : [2000+k for k in range(0,24)]}
  cData = pd.DataFrame(CPcountryData)
  val1 = []
  val2 = []
  for i in range(0,len(year)):
    value1Data = CPitem1df[CPitem1df['Year'] == year[i]]
    val1.append(round(np.sum(value1Data['Value'])))
    value2Data = CPitem2df[CPitem2df['Year'] == year[i]]
    val2.append(round(np.sum(value2Data['Value'])))

  valData = {'Year' : year,
            'Consumer Prices' : val1,
            'Food Price Inflation' : val2 }

  vData = pd.DataFrame(valData)
  vData = pd.merge(cData, vData, on='Year', how='left')

  CPData = pd.concat([CPData, vData], ignore_index=True)

CPData

# %% [markdown]
# Crop Production Indicators


# %% In [10]:
QCLfile = "Crops production indicators - FAOSTAT_data_en_2-22-2024.csv"

QCLdf = pd.read_csv(QCLfile)
QCLdf

# %% In [11]:
QCLcountries = []

for country in QCLdf['Area']:
  if country not in QCLcountries:
    QCLcountries.append(country)

# %% In [12]:
QCLcountrydf = QCLdf.loc[QCLdf['Area'] == 'Afghanistan'].copy()

# %% In [13]:
QCLcrops = []

for crop in QCLcountrydf['Item']:
  if crop not in QCLcrops:
    QCLcrops.append(crop)

print(QCLcrops)

# %% In [14]:
data = {'Country' : [QCLcountries[0] for i in range(0,23)],
        'Year' : [2000+i for i in range(0,23)]}

QCLData = pd.DataFrame(data)

# %% In [15]:
for i in range(0,len(QCLcrops)):
  cropdf = QCLcountrydf[QCLcountrydf['Item'] == QCLcrops[i]]
  cropYield = cropdf['Value'].tolist()
  QCLData.insert(i+2,f'{QCLcrops[i]} Yield',cropYield)

# %% In [16]:
for i in range(1,len(QCLcountries)): #len(countries)
  countrydf = QCLdf.loc[QCLdf['Area'] == QCLcountries[i]].copy()
  crops = []

  for crop in countrydf['Item']:
    if crop not in crops:
      crops.append(crop)

  data = {'Country' : [QCLcountries[i] for k in range(0,23)],
          'Year' : [2000+k for k in range(0,23)]}
  processed = pd.DataFrame(data)

  for j in range(0,len(crops)):
    cropdf = countrydf[countrydf['Item'] == crops[j]]
    cropYield = cropdf[['Year','Value']].copy()
    cropYield = cropYield.rename(columns={'Value': f'{crops[j]} Yield'})
    processed = pd.merge(processed, cropYield, on='Year', how='left')

  QCLData = pd.concat([QCLData, processed], ignore_index=True)

QCLData

# %% In [17]:
QCLtotal = []

for row in range(len(QCLData)):
  QCLtotal.append(QCLData.iloc[row,2:len(QCLData.columns)].sum())
QCLData.insert(len(QCLData.columns), 'Total Yield', QCLtotal)

QCLcolumns = QCLData.columns
for i in range(2,len(QCLcolumns)-1):
  QCLData = QCLData.drop(columns = QCLcolumns[i])
QCLData

# %% [markdown]
# Employment


# %% In [18]:
OEAfile = "Employment - FAOSTAT_data_en_2-27-2024.csv"

OEAdf = pd.read_csv(OEAfile)
OEAdf

# %% In [19]:
OEAitems = []

for item in OEAdf['Indicator']:
  if item not in OEAitems:
    OEAitems.append(item)

OEAitem = OEAitems[1]

OEAcountry = []

for cont in OEAdf['Area']:
  if cont not in OEAcountry:
    OEAcountry.append(cont)

# %% In [20]:
OEAcountrydf = OEAdf[(OEAdf['Area'] == OEAcountry[0])&(OEAdf['Indicator'] == OEAitem)].copy()
OEAData = OEAcountrydf[['Area','Year','Value']].copy()
OEAcountrydf

# %% In [21]:
for i in range(1,len(OEAcountry)):
  OEAcountrydf = OEAdf[(OEAdf['Area'] == OEAcountry[i])&(OEAdf['Indicator'] == OEAitem)].copy()
  Data = OEAcountrydf[['Area','Year','Value']].copy()
  OEAData = pd.concat([OEAData, Data], ignore_index=True)

OEAData = OEAData.rename(columns={'Area': 'Country'})
OEAData = OEAData.rename(columns={'Value': 'Employment'})

OEAData

# %% [markdown]
# Food Balances Indicators


# %% In [22]:
FBSfile = "Food balances indicators - FAOSTAT_data_en_2-22-2024.csv"

FBSdf = pd.read_csv(FBSfile)
FBSdf

# %% In [23]:
FBSitems = []

for item in FBSdf['Item']:
  if item not in FBSitems:
    FBSitems.append(item)

FBScountry = []

for cont in FBSdf['Area']:
  if cont not in FBScountry:
   FBScountry.append(cont)

FBSyears = []

for year in FBSdf['Year']:
  if year not in FBSyears:
    FBSyears.append(year)

# %% In [24]:
FBScountrydf = FBSdf[(FBSdf['Area'] == FBScountry[0])&(FBSdf['Element'] == 'Export Quantity')]
FBScountrydf

# %% In [25]:
data = {'Country' : [FBScountry[0] for i in range(0,len(FBSyears))],
          'Year' : FBSyears}

FBSData = pd.DataFrame(data)

for i in range(0,len(FBSitems)):
    FBSitemdf = FBScountrydf[FBScountrydf['Item'] == FBSitems[i]]
    itemQuantity = FBSitemdf[['Year','Value']].copy()
    itemQuantity = itemQuantity.rename(columns={'Value': f'{FBSitems[i]} Quantity'})
    FBSData = pd.merge(FBSData, itemQuantity, on='Year', how='left')

FBSData

# %% In [26]:
for i in range(1,len(FBScountry)):
  FBScountrydf = FBSdf[(FBSdf['Area'] == FBScountry[i]) & (FBSdf['Element'] == 'Export Quantity')].copy()

  FBSitems = []

  for item in FBScountrydf['Item']:
    if item not in FBSitems:
      FBSitems.append(item)

  FBSyears = []

  for year in FBScountrydf['Year']:
    if year not in FBSyears:
      FBSyears.append(year)
  FBSdata = {'Country' : [FBScountry[i] for k in range(0,len(FBSyears))],
          'Year' : FBSyears}
  FBSprocessed = pd.DataFrame(FBSdata)

  for j in range(0,len(FBSitems)):
    FBSitemdf = FBScountrydf[FBScountrydf['Item'] == FBSitems[j]]
    FBSitemQuantity = FBSitemdf[['Year','Value']].copy()
    FBSitemQuantity = FBSitemQuantity.rename(columns={'Value': f'{FBSitems[j]} Quantity'})
    FBSprocessed = pd.merge(FBSprocessed,FBSitemQuantity, on='Year', how='left')

  FBSData = pd.concat([FBSData,FBSprocessed], ignore_index = True)
FBSData

# %% In [27]:
FBStotal = []

for row in range(len(FBSData)):
  FBStotal.append(FBSData.iloc[row,2:len(FBSData.columns)].sum())
FBSData.insert(len(FBSData.columns), 'Total Quantity', FBStotal)

FBScolumns = FBSData.columns
for i in range(2,len(FBScolumns)-1):
  FBSData = FBSData.drop(columns = FBScolumns[i])
FBSData

# %% [markdown]
# Foreign Direct Investment


# %% In [28]:
FDIfile = "Foreign direct investment - FAOSTAT_data_en_2-27-2024.csv"

FDIdf = pd.read_csv(FDIfile)
FDIdf

# %% In [29]:
FDIitems = []

for item in FDIdf['Item']:
  if item not in FDIitems:
    FDIitems.append(item)
FDIitem = FDIitems[2]

FDIcountry = []

for cont in FDIdf['Area']:
  if cont not in FDIcountry:
    FDIcountry.append(cont)

FDIyears = []

for year in FDIdf['Year']:
  if year not in FDIyears:
    FDIyears.append(year)

# %% In [30]:
FDIcountrydf = FDIdf[(FDIdf['Area'] == FDIcountry[0])]
FDIcountrydf

# %% In [31]:
FDIdata = {'Area' : [FDIcountry[0] for i in range(0,len(FDIyears))],
          'Year' : FDIyears}

FDIData = pd.DataFrame(FDIdata)

FDIitemdf = FDIcountrydf[FDIcountrydf['Item'] == FDIitem]
FDIvalue = FDIitemdf[['Year','Value']].copy()
FDIData = pd.merge(FDIData, FDIvalue, on='Year', how='left')

FDIData

# %% In [32]:
for i in range(1,len(FDIcountry)):
  FDIcountrydf = FDIdf[(FDIdf['Area'] == FDIcountry[i])&(FDIdf['Item'] == FDIitem)].copy()
  Data = FDIcountrydf[['Area','Year','Value']].copy()
  FDIData = pd.concat([FDIData, Data], ignore_index=True)

FDIData = FDIData.rename(columns={'Area': 'Country'})
FDIData = FDIData.rename(columns={'Value': FDIitem})

FDIData

# %% [markdown]
# Pesticides


# %% In [33]:
RPfile = "Pesticides use - FAOSTAT_data_en_2-27-2024.csv"

RPdf = pd.read_csv(RPfile)
RPdf

# %% In [34]:
RPelms = []

for elm in RPdf['Element']:
  if elm not in RPelms:
    RPelms.append(elm)
RPelm = RPelms[0]

RPitems = []

for item in RPdf['Item']:
  if item not in RPitems:
    RPitems.append(item)
RPitem = RPitems[0]

RPcountry = []

for cont in RPdf['Area']:
  if cont not in RPcountry:
    RPcountry.append(cont)

RPyears = []

for year in RPdf['Year']:
  if year not in RPyears:
    RPyears.append(year)

# %% In [35]:
RPcountrydf = RPdf[(RPdf['Area'] == RPcountry[0])&(RPdf['Element'] == RPelm)].copy()
RPcountrydf

# %% In [36]:
RPdata = {'Area' : [RPcountry[0] for i in range(0,len(RPyears))],
          'Year' : RPyears}

RPData = pd.DataFrame(RPdata)

RPitemdf = RPcountrydf[(RPcountrydf['Item'] == RPitem)&(RPcountrydf['Element'] == RPelm)].copy()
RPvalue = RPitemdf[['Year','Value']].copy()
RPData = pd.merge(RPData, RPvalue, on='Year', how='left')

RPData

# %% In [37]:
for i in range(1,len(RPcountry)):
  RPcountrydf = RPdf[(RPdf['Area'] == RPcountry[i])&(RPdf['Item'] == RPitem)&(RPdf['Element'] == RPelm)].copy()
  Data = RPcountrydf[['Area','Year','Value']].copy()
  RPData = pd.concat([RPData, Data], ignore_index=True)

RPData = RPData.rename(columns={'Area': 'Country'})
RPData = RPData.rename(columns={'Value': RPitem})

RPData

# %% [markdown]
# Land Use


# %% In [38]:
RLfile = "Land use - FAOSTAT_data_en_2-22-2024.csv"

RLdf = pd.read_csv(RLfile)
RLdf

# %% In [39]:
RLitems = []

for item in RLdf['Item']:
  if item not in RLitems:
    RLitems.append(item)
RLitem = RLitems[3]

RLcountry = []

for cont in RLdf['Area']:
  if cont not in RLcountry:
    RLcountry.append(cont)

RLyears = []

for year in RLdf['Year']:
  if year not in RLyears:
    RLyears.append(year)

# %% In [40]:
RLcountrydf = RLdf[(RLdf['Area'] == RLcountry[0])]
RLcountrydf

# %% In [41]:
RLdata = {'Area' : [RLcountry[0] for i in range(0,len(RLyears))],
        'Year' : RLyears}

RLData = pd.DataFrame(RLdata)

RLitemdf = RLcountrydf[RLcountrydf['Item'] == RLitem]
RLvalue = RLitemdf[['Year','Value']].copy()
RLData = pd.merge(RLData, RLvalue, on='Year', how='left')

RLData

# %% In [42]:
for i in range(1,len(RLcountry)):
  RLcountrydf = RLdf[(RLdf['Area'] == RLcountry[i])&(RLdf['Item'] == RLitem)].copy()
  Data = RLcountrydf[['Area','Year','Value']].copy()
  RLData = pd.concat([RLData, Data], ignore_index=True)

RLData = RLData.rename(columns={'Area': 'Country'})
RLData = RLData.rename(columns={'Value': RLitem})

RLData

# %% [markdown]
# Temperature Change


# %% In [43]:
ETfile = "Land temperature change - FAOSTAT_data_en_2-27-2024.csv"

ETdf = pd.read_csv(ETfile)
ETdf

# %% In [44]:
ETelms = []

for elm in ETdf['Element']:
  if elm not in ETelms:
    ETelms.append(elm)
ETelm = ETelms[0]

ETmonths = []

for month in ETdf['Months']:
  if month not in ETmonths:
    ETmonths.append(month)
ETmonth = ETmonths[-1]

ETcountry = []

for cont in ETdf['Area']:
  if cont not in ETcountry:
    ETcountry.append(cont)

ETyears = []

for year in ETdf['Year']:
  if year not in ETyears:
    ETyears.append(year)

# %% In [45]:
ETcountrydf = ETdf[(ETdf['Area'] == ETcountry[0])&(ETdf['Element'] == ETelm)]
ETcountrydf

# %% In [46]:
ETdata = {'Area' : [ETcountry[0] for i in range(0,len(ETyears))],
        'Year' : ETyears}

ETData = pd.DataFrame(ETdata)

ETitemdf = ETcountrydf[ETcountrydf['Months'] == ETmonth]
ETvalue = ETitemdf[['Year','Value']].copy()
ETData = pd.merge(ETData, ETvalue, on='Year', how='left')

ETData

# %% In [47]:
for i in range(1,len(ETcountry)):
  ETcountrydf = ETdf[(ETdf['Area'] == ETcountry[i])&(ETdf['Months'] == ETmonth)&(ETdf['Element'] == ETelm)].copy()
  Data = ETcountrydf[['Area','Year','Value']].copy()
  ETData = pd.concat([ETData, Data], ignore_index=True)

ETData = ETData.rename(columns={'Area': 'Country'})
ETData = ETData.rename(columns={'Value': ETelm})

ETData

# %% [markdown]
# Export Value


# %% In [48]:
TCLfile = "Food trade indicators - FAOSTAT_data_en_2-22-2024.csv"

TCLdf = pd.read_csv(TCLfile)
TCLdf

# %% In [49]:
TCLelms = []

for elm in TCLdf['Element']:
  if elm not in TCLelms:
    TCLelms.append(elm)
TCLelm = TCLelms[1]

TCLitems = []

for item in TCLdf['Item']:
  if item not in TCLitems:
    TCLitems.append(item)

TCLcountry = []

for cont in TCLdf['Area']:
  if cont not in TCLcountry:
    TCLcountry.append(cont)

TCLyears = []

for year in TCLdf['Year']:
  if year not in TCLyears:
    TCLyears.append(year)

# %% In [50]:
TCLcountrydf = TCLdf[(TCLdf['Area'] == TCLcountry[0])&(TCLdf['Element'] == TCLelm)]
TCLcountrydf

# %% In [51]:
TCLdata = {'Country' : [TCLcountry[0] for i in range(0,len(TCLyears))],
          'Year' : TCLyears}

TCLData = pd.DataFrame(TCLdata)

for i in range(0,len(TCLitems)):
    TCLitemdf = TCLcountrydf[TCLcountrydf['Item'] == TCLitems[i]]
    TCLitemValue = TCLitemdf[['Year','Value']].copy()
    TCLitemValue = TCLitemValue.rename(columns={'Value': f'{TCLitems[i]} Value'})
    TCLData = pd.merge(TCLData, TCLitemValue, on='Year', how='left')

TCLData

# %% In [52]:
for i in range(1,len(TCLcountry)):
  TCLcountrydf = TCLdf[(TCLdf['Area'] == TCLcountry[i]) & (TCLdf['Element'] == TCLelm)].copy()

  TCLitems = []

  for item in TCLcountrydf['Item']:
    if item not in TCLitems:
      TCLitems.append(item)

  TCLyears = []

  for year in TCLdf['Year']:
    if year not in TCLyears:
      TCLyears.append(year)

  TCLdata = {'Country' : [TCLcountry[i] for k in range(0,len(TCLyears))],
          'Year' : TCLyears}
  TCLprocessed = pd.DataFrame(TCLdata)

  for j in range(0,len(TCLitems)):
    TCLitemdf = TCLcountrydf[TCLcountrydf['Item'] == TCLitems[j]]
    TCLitemValue = TCLitemdf[['Year','Value']].copy()
    TCLitemValue = TCLitemValue.rename(columns={'Value': f'{TCLitems[j]} Value'})
    TCLprocessed = pd.merge(TCLprocessed,TCLitemValue, on='Year', how='left')

  TCLData = pd.concat([TCLData,TCLprocessed], ignore_index = True)
TCLData

# %% In [53]:
TCLtotal = []

for row in range(len(TCLData)):
  TCLtotal.append(TCLData.iloc[row,2:len(TCLData.columns)].sum())
TCLData.insert(len(TCLData.columns), 'Total Export Value', TCLtotal)

TCLcolumns = TCLData.columns
for i in range(2,len(TCLcolumns)-1):
  TCLData = TCLData.drop(columns = TCLcolumns[i])
TCLData

# %% [markdown]
# Mergeing All Data


# %% In [54]:
finalData1_2 = pd.merge(QCLData, CPData, on=['Country', 'Year'], how='outer')
finalData1_2 = finalData1_2.sort_values(by=['Country', 'Year'])
finalData1_2

# %% In [55]:
finalData1_3 = pd.merge(finalData1_2, OEAData, on=['Country', 'Year'], how='outer')
finalData1_3 = finalData1_3.sort_values(by=['Country', 'Year'])
finalData1_3

# %% In [56]:
finalData1_4 = pd.merge(finalData1_3, FBSData, on=['Country', 'Year'], how='outer')
finalData1_4 = finalData1_4.sort_values(by=['Country', 'Year'])
finalData1_4

# %% In [57]:
finalData1_5 = pd.merge(finalData1_4, FDIData, on=['Country', 'Year'], how='outer')
finalData1_5 = finalData1_5.sort_values(by=['Country', 'Year'])
finalData1_5

# %% In [58]:
finalData1_6 = pd.merge(finalData1_5, RPData, on=['Country', 'Year'], how='outer')
finalData1_6 = finalData1_6.sort_values(by=['Country', 'Year'])
finalData1_6

# %% In [59]:
finalData1_7 = pd.merge(finalData1_6, RLData, on=['Country', 'Year'], how='outer')
finalData1_7 = finalData1_7.sort_values(by=['Country', 'Year'])
finalData1_7

# %% In [60]:
finalData1_8 = pd.merge(finalData1_7, ETData, on=['Country', 'Year'], how='outer')
finalData1_8 = finalData1_8.sort_values(by=['Country', 'Year'])
finalData1_8

# %% In [61]:
finalData1_9 = pd.merge(finalData1_8, TCLData, on=['Country', 'Year'], how='inner')
finalData1_9 = finalData1_9.sort_values(by=['Country', 'Year'])
finalData1_9

# %% [markdown]
# Adding the Label Variable


# %% In [62]:
export_value = []
for country in finalData1_9['Country'].unique():
  export = []
  countryexp = finalData1_9[finalData1_9['Country'] == country]
  export = countryexp['Total Export Value'].tolist()
  export.append(0)
  export.append(0)
  export.append(0)
  export.pop(0)
  export.pop(0)
  export.pop(0)
  export_value = export_value + export

finalData1_9.insert(len(finalData1_9.columns),'Total Export Value After 3 Years',export_value)
finalData1_9

# %% [markdown]
# Exploratory Data Analysis


# %% [markdown]
# Checking the Data Statistics


# %% In [63]:
countries = finalData1_9['Country'].unique().tolist()
print(f'There are {len(countries)} unique Countries in the dataset')

# %% [markdown]
# Droping the countries and years columns from data to check statistics of all other columns

# %% In [64]:
data_with_cy = finalData1_9
data_with_cy = data_with_cy[(data_with_cy['Year'] >=2000)&(data_with_cy['Year'] < 2020)]
data_with_cy

# %% In [65]:
data = data_with_cy
data = data.drop(columns = ['Country','Year'])
data

# %% In [66]:
columns = data.columns.tolist()
print('The columns present in the data are: ', columns)

# %% In [67]:
data.info()

# %% In [68]:
lengths = [len(data[col]) for col in columns]

# %% In [69]:
counts = [data[col].count() for col in columns]

# %% In [70]:
missingVals = [(lengths[i] - counts[i]) for i in range(0,len(lengths))]

# %% In [71]:
maxs = [data[col].max() for col in columns]

# %% In [72]:
mins = [data[col].min() for col in columns]

# %% In [73]:
modes = [data[col].mode() for col in columns]

# %% In [74]:
means = [data[col].mean() for col in columns]

# %% In [75]:
medians = [data[col].median() for col in columns]

# %% In [76]:
stds = [data[col].std() for col in columns]

# %% In [77]:
quantiles = [data[col].quantile([.25, .5, .75]) for col in columns]

# %% In [78]:
quants = { 'Columns' : columns,
           'Total Values' : lengths,
           'Non Zero Values' : counts,
           'Missing Values' : missingVals,
           'Maximum Values' : maxs,
           'Minimum Values' : mins,
           'Mode Values': [[all for all in mode] for mode in modes],
           'Mean Values' : means,
           'Median Values': medians,
           'Standard Deviation' : stds,
           'Quantiles [0.25 0.50 0.75]' : [[quant for quant in quantile] for quantile in quantiles]
           }

before_processing_statistics = pd.DataFrame(quants)
before_processing_statistics

# %% [markdown]
# Filtering the Data to Remove NaNs


# %% [markdown]
# Droping the years from 1991 to 1999 as most of the values in them were NaN
# Alsodropping the last three years i.e. 2020,2021,2022 because for these, we do not have values in 'Total Export Value After 3 Years.

# %% In [79]:
data = finalData1_9[(finalData1_9['Year'] >= 2000)&(data_with_cy['Year'] < 2020)]
data = data.reset_index()
data = data.drop(columns = ['index' , 'Country', 'Year'])
data

# %% In [80]:
data.replace(0, np.nan, inplace=True)

# %% In [81]:
columns = data.columns.tolist()
print(columns)

# %% [markdown]
# Filling the NaN values using data imputation. The method being used is kNN with the number of neighbors set to 3.

# %% In [82]:
imputer = KNNImputer(n_neighbors=3)
imputer.fit(data)

imputdf = pd.DataFrame(imputer.transform(data), columns=data.columns)
imputdf = pd.DataFrame(imputer.fit_transform(imputdf), columns=imputdf.columns)

imputdf

# %% [markdown]
# Filtering Data to Remove Negative Values


# %% [markdown]
# Replacing the negative values from the imputed data with the mean of the column in which the value is present if there are any negative values.

# %% In [83]:
def replace_negative_with_mean(value, mean):
    return mean if value < 0 else value

if (imputdf < 0).any().any():
    print("There are negative values in the Imputed DataFrame.")
    for column in imputdf.columns:
       imputdf[column] = imputdf[column].apply(lambda x: replace_negative_with_mean(x, (means[columns.index(column)])))
    print('The negative values have been removed')
else:
    print("There are no negative values in the Imputed DataFrame.")

# %% [markdown]
# Filtering Data to Remove Outliers


# %% [markdown]
# Replacing the outliers in the data with mean values. The outliers are being decided based on their z score which is then compared to the standard deviation of the columns in whihc values are present. If the z score i greater than absolute of threshold which is two times the standard deviation, then the value is considered an outlier and is replaced by the mean of that column.

# %% In [84]:
imputeddf = imputdf.copy()

# Function to replace outliers with mean
def replace_outliers_with_mean(data, column, threshold=2):
    z_scores = stats.zscore(data[column])
    outliers = (z_scores > threshold) | (z_scores < -threshold)
    data.loc[outliers, column] = data.loc[~outliers, column].mean()
    return data

# Apply replacement function to each column
for column in imputdf.columns:
    imputeddf = replace_outliers_with_mean(imputeddf, column)

imputeddf

# %% [markdown]
# Checking for negative values again and remoivng them if present

# %% In [85]:
if (imputdf < 0).any().any():
    print("There are negative values in the Imputed DataFrame.")
    for column in imputeddf.columns:
       imputeddf[column] = imputeddf[column].apply(lambda x: replace_negative_with_mean(x, (means[columns.index(column)])))
    print('The negative values have been removed')
else:
    print("There are no negative values in the Imputed DataFrame.")

# %% [markdown]
# Checking Data Statistics After Removing NaNs


# %% [markdown]
# Checking the statistics of Data again to see the difference after processing

# %% In [86]:
lengths = [len(imputeddf[col])for col in columns]

# %% In [87]:
counts = [imputeddf[col].count() for col in columns]

# %% In [88]:
missingVals = [(lengths[i] - counts[i]) for i in range(0,len(lengths))]

# %% In [89]:
maxs = [imputeddf[col].max() for col in columns]

# %% In [90]:
mins = [imputeddf[col].min() for col in columns]

# %% In [91]:
modes = [imputeddf[col].mode() for col in columns]

# %% In [92]:
means = [imputeddf[col].mean() for col in columns]

# %% In [93]:
medians = [imputeddf[col].median() for col in columns]

# %% In [94]:
stds = [imputeddf[col].std() for col in columns]

# %% In [95]:
quantiles = [imputeddf[col].quantile([.25, .5, .75]) for col in columns]

# %% In [96]:
quants = { 'Columns' : columns,
           'Total Values' : lengths,
           'Non Zero Values' : counts,
           'Missing Values' : missingVals,
           'Maximum Values' : maxs,
           'Minimum Values' : mins,
           'Mode Values': [[all for all in mode] for mode in modes],
           'Mean Values' : means,
           'Median Values': medians,
           'Standard Deviation' : stds,
           'Quantiles [0.25 0.50 0.75]' : [[quant for quant in quantile] for quantile in quantiles]
           }

statistics = pd.DataFrame(quants)
statistics

# %% [markdown]
# Adding Country and Year columns again to the dataframe for EDA.

# %% In [97]:
imputeddf.insert(0,'Year',data_with_cy['Year'].tolist(),True)
imputeddf.insert(0,'Country',data_with_cy['Country'].tolist(),True)
imputeddf

# %% [markdown]
# Visualizing Data


# %% [markdown]
# Plotting Histograms of Columns to see their distribution

# %% In [98]:
for col in columns:
  imputeddf[col].hist()
  plt.title('Histogram')
  plt.xlabel(f'{col}')
  plt.ylabel('Frequency of Values')
  plt.tight_layout()
  plt.show()

# %% [markdown]
# Plotting Scatter plots between Export Value and other features to see their relation

# %% In [99]:
for col in columns:
  imputeddf.plot.scatter(x=col, y='Total Export Value After 3 Years')
  plt.title(f'Scatter Plot of {col} vs Total Export Value')
  plt.tight_layout()
  plt.show()

# %% [markdown]
# For Further analysis, we will shortlist countries based on the maximum export value over the given period. The shortlisted countries will be picked to analyse the trend of each column over time.

# %% In [100]:
countries = imputeddf['Country'].unique()
column = imputeddf.columns
sums = {}
for country in countries:
  countrydf = imputeddf[imputeddf['Country'] == country]
  sum = countrydf[column[11]].sum()
  sums[country]= sum

sorted_sums = OrderedDict(sorted(sums.items(), key=lambda x: x[1], reverse=True))
shortlist = list(sorted_sums.keys())[:10]

shortlist

# %% [markdown]
# Trend of each feature with time for the shortlisted countries

# %% In [101]:
column = imputeddf.columns.tolist()
column.pop(0)
column.pop(0)
print(columns)
for country in shortlist:
  countrydf = imputeddf[imputeddf['Country'] == country]
  fig, axes = plt.subplots(nrows=3, ncols=4, figsize=(20,10))
  axes = axes.flatten()
  for i, col in enumerate(column):
    coefficients = np.polyfit(countrydf['Year'], countrydf[col], 1)  # 1 stands for a linear fit
    polynomial = np.poly1d(np.polyfit(countrydf['Year'], countrydf[col], 1))
    trend_line = polynomial(countrydf['Year'])
    countrydf.plot(x='Year', y=col, kind='line', marker='o', ax=axes[i], label='Data Line')
    axes[i].plot(countrydf['Year'], trend_line, color='red', label='Trend Line')
    axes[i].set_title(f'{country}')
    axes[i].set_xlabel('Year')
    axes[i].set_ylabel(f'{col}')
    axes[i].grid(True)
  plt.tight_layout()

# %% [markdown]
# Finding Correlation Between Features


# %% In [102]:
correlations = imputeddf[columns].corr()
correlations

# %% [markdown]
# Selecting Features with Correlation greater than the a threshold of 0.4 and less than the threshold of -0.4

# %% In [103]:
index = 1
features = []
for i in range (0,len(correlations.columns)):
  j = len(correlations)-1
  if round(correlations.iloc[i,j],1) >= 0.4:
      if i != j:
          print('Relation', index)
          index += 1
          print(f'{columns[i]} have direct relation with {columns[j]}')
          features.append(correlations.columns[i])
  elif round(correlations.iloc[i,j],1) <= -0.4:
      print(f'{columns[i]} have inverse relation with {columns[j]}')
      print('Relation', index)
      index += 1
      features.append(correlations.columns[i])

print('\n\nThe Features Extracted from Correlations are: ',features)

# %% [markdown]
# Creating a Dataframe with selected Features

# %% In [104]:
featuresdf = imputeddf[features]
featuresdf.insert(0,'Year',imputeddf['Year'].tolist(),True)
featuresdf.insert(0,'Country',imputeddf['Country'].tolist(),True)
featuresdf = pd.merge(featuresdf,imputeddf[['Country','Year','Total Export Value After 3 Years']], on = ['Country','Year'], how = 'inner')
featuresdf

# %% In [105]:
len(countries)

# %% [markdown]
# Forecasting Export Values


# %% [markdown]
# MLP Regression Model


# %% In [106]:
assert 'Country' in featuresdf.columns
assert 'Year' in featuresdf.columns
assert 'Total Yield' in featuresdf.columns
assert 'Total Quantity' in featuresdf.columns
assert 'Pesticides (total)' in featuresdf.columns
assert 'Total Export Value' in featuresdf.columns
assert 'Total Export Value After 3 Years' in featuresdf.columns

predsdf = pd.DataFrame()

for i in range(0,len(countries)):
  print(f'Iteration for {countries[i]}, {i+1}/{len(countries)+1}')
  countrydf = featuresdf[featuresdf['Country'] == countries[i]]
  X = countrydf[['Country', 'Year', 'Total Yield', 'Total Quantity', 'Pesticides (total)', 'Total Export Value']]
  y = countrydf['Total Export Value After 3 Years']

  X_train_full, X_test, y_train_full, y_test = train_test_split(X, y, test_size=0.2, random_state=42, shuffle=False)

  X_train, X_val, y_train, y_val = train_test_split(X_train_full, y_train_full, test_size=0.2, random_state=42, shuffle=False)

  preprocessor = ColumnTransformer(
      transformers=[
          ('num', StandardScaler(), ['Year', 'Total Yield', 'Total Quantity', 'Pesticides (total)', 'Total Export Value']),
          ('cat', OneHotEncoder(sparse=False), ['Country'])
      ])

  X_train_scaled = preprocessor.fit_transform(X_train)
  X_val_scaled = preprocessor.transform(X_val)
  X_test_scaled = preprocessor.transform(X_test)

  model = Sequential([
      Dense(75, activation='relu', input_shape=(X_train_scaled.shape[1],)),
      Dropout(0.3),
      Dense(50, activation='relu'),
      Dropout(0.3),
      Dense(25, activation='relu'),
      Dropout(0.3),
      Dense(1, activation='linear')  # Linear activation for regression
  ])

  model.compile(optimizer='adam', loss='mse')

  early_stopping = EarlyStopping(monitor='val_loss', patience=10, restore_best_weights=True)
  reduce_lr = ReduceLROnPlateau(monitor='val_loss', factor=0.2, patience=5, min_lr=0.0001)

  model.fit(X_train_scaled, y_train, epochs=500, batch_size=32, validation_data=(X_val_scaled, y_val), callbacks=[early_stopping, reduce_lr])

  #test_loss = model.evaluate(X_test_scaled, y_test)
  #print(f'Test Loss: {test_loss}')

  country = [countries[i] for k in range(len(y_test))]
  year = pd.DataFrame(X_test['Year'])
  countriesdf = pd.DataFrame(country)
  y_pred = model.predict(X_test_scaled)
  y_preddf = pd.DataFrame(y_pred)

  results = pd.concat([countriesdf.reset_index(drop=True),year.reset_index(drop=True),y_preddf.reset_index(drop=True), y_test.reset_index(drop=True)], axis=1, ignore_index=True)
  predsdf = pd.concat([predsdf,results])

# %% In [107]:
predsdf.columns = ['Country', 'Year', 'Predicted Values', 'Original Values']
predsdf.reset_index(drop=True)

# %% In [108]:
def calculate_errors(true_values, predicted_values):
    # Convert arrays to numpy arrays to ensure compatibility
    true_values = np.array(true_values)
    predicted_values = np.array(predicted_values)

    # Calculate absolute errors
    absolute_errors = np.abs(predicted_values - true_values)

    # Calculate percentage error
    percentage_error = (absolute_errors / np.abs(true_values)) * 100

    # Calculate relative error
    relative_error = (absolute_errors / np.abs(true_values))

    # Calculate average errors
    avg_percentage_error = np.mean(percentage_error)
    avg_relative_error = np.mean(relative_error)

    return avg_percentage_error, avg_relative_error

# %% In [109]:
def calculate_normalized_errors(y_true, y_pred):
    # Calculate MSE, RMSE, and MAE
    mse = np.mean((y_true - y_pred) ** 2)
    rmse = np.sqrt(mse)
    mae = np.mean(np.abs(y_true - y_pred))

    # Calculate the range of true values
    range_true = np.max(y_true) - np.min(y_true)

    # Calculate normalized errors
    nmse = mse / range_true
    nrmse = rmse / range_true
    nmae = mae / range_true

    return nmse, nrmse, nmae

# %% In [110]:
original_values = predsdf['Original Values']
predicted_values = predsdf['Predicted Values']

# %% In [111]:
rmse_value = np.sqrt(mean_squared_error(original_values, predicted_values))
mse_value = mean_squared_error(original_values, predicted_values)
mae_value = mean_absolute_error(original_values, predicted_values)
nmse_value, nrmse_value, nmae_value = calculate_normalized_errors(original_values, predicted_values)
print("The Root Mean Square Error between the predicted value and observed value is:", rmse_value)
print("The Normalized Root Mean Square Error between the predicted value and observed value is:", nrmse_value)
print("The Mean Square Error between the predicted value and observed value is:", mse_value)
print("The Normalized Mean Square Error between the predicted value and observed value is:", nmse_value)
print("The Mean Absolute Error between the predicted value and observed value is:", mae_value)
print("The Normalized Mean Absolute Error between the predicted value and observed value is:", nmae_value)

percentage_error, relative_error = calculate_errors(original_values, predicted_values)
print("The Relative Error between the predicted value and observed value is", relative_error)
print("The Percentage Error between the predicted value and observed value is", percentage_error)

r2 = r2_score(original_values, predicted_values)
print("The R2 Score between the predicted value and observed value is", r2)

# %% In [113]:
predsdf.to_csv('results.csv', index=False)

# %% In [ ]:

